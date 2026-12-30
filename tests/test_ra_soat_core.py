"""ui/core/ra_soat.py (mức cảnh báo, thay đổi, giá trị ô form, ô ngày / diện tích / loại đất) và phần đọc JSON hồ sơ của ui/core/images.py."""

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
    r.update({'_id': _id, '_ma_ho_so': _id.split('#')[0], '_trang_thai': review.STATUS_PENDING, '_ghi_chu_kiem': '',
              '_file_gcn': 'A-GCN.pdf', '_file_gt': 'A-GT.pdf', '_rel': 'Chủ trên GCN', '_phan_loai': 'Đủ C, D, I, J', '_issues': '',
              'C': 'AB 1', 'D': date(2003, 1, 1), 'H': 'A', 'I': '012345678901', 'J': date(1970, 1, 1), 'T': '1', 'U': '2', 'AA': 10.0})
    r.update(kw)
    return r


def test_tinh_thay_doi():
    row = _row('A#1', E='')
    vals = {'C': 'AB 1', 'E': None, 'H': 'A', 'AA': 10.0, 'D': date(2003, 1, 1)}
    assert ra_soat.row_changes(row, vals, review.STATUS_PENDING, '') == {}           # None ≡ '' → không đổi
    vals['C'] = 'AB 2'
    ch = ra_soat.row_changes(row, vals, review.STATUS_DONE, 'xem ảnh')
    assert ch == {'C': 'AB 2', '_trang_thai': review.STATUS_DONE, '_ghi_chu': 'xem ảnh'}


def test_gia_tri_widget():
    assert ra_soat.widget_value('D', '') == '' and ra_soat.widget_value('D', date(2003, 1, 1)) == '01/01/2003'    # ô chữ
    assert ra_soat.widget_value('AA', '') == '' and ra_soat.widget_value('AA', 86.3) == '86.3'      # ô chữ dấu chấm (03/11/2026)
    assert ra_soat.widget_value('C', None) == '' and ra_soat.widget_value('C', 5) == '5'


def test_lua_chon_loai_dat():
    """Ô Z / AE chọn mã loại đất (phổ biến ODT, ONT, LUK, LUC, RSX trước, rồi mã khác A–Z) (02/11/2026); giá trị
    đang có ngoài danh sách vẫn hiện để Lưu ô khác không xóa nó."""
    ma = ra_soat.template_land_type_codes()
    assert {'ODT', 'LUC', 'TMD'} <= set(ma)                                       # đọc từ land-classification-codes.json
    ds = ra_soat.land_type_options('', ma)
    assert ds[:6] == ['', 'ODT', 'ONT', 'LUK', 'LUC', 'RSX'] and len(ds) == len(set(ds)) and ds.index('BCS') > ds.index('DGT')
    assert ra_soat.land_type_options('ONT+CLN', ma)[:3] == ['', 'ONT+CLN', 'ODT'] and ra_soat.land_type_options('LUC', ma) == ds
    assert ra_soat.land_type_options('', ())[:6] == ds[:6]                         # file mã hỏng: còn mã phổ biến
    assert ra_soat.LAND_TYPE_COLUMNS == ('Z', 'AE', 'AJ') and set(ra_soat.LAND_TYPE_COLUMNS) <= {c for c, _ in review.DATA_COLUMNS}


def test_o_dien_tich_dau_cham():
    """Ô diện tích AA / AF là ô chữ (03/11/2026, người dùng yêu cầu phần thập phân bắt buộc dấu chấm — number_input hiện "3,8" theo ngôn
    ngữ trình duyệt): hiện số với dấu chấm, bỏ số 0 thừa; Lưu: chữ không đổi giữ nguyên giá trị cũ (kể cả chữ OCR lạ), gõ dấu phẩy / chữ /
    số âm → ValueError có câu báo, trống → None."""
    import pytest
    c = ra_soat.area_text
    assert (c(3.8), c(95.0), c(3.7606), c(1436.3), c(123456.5), c(''), c(None), c('3,8')) == \
        ('3.8', '95', '3.7606', '1436.3', '123456.5', '', '', '3,8')
    t = ra_soat.area_from_input
    assert t('12.5', 3.8) == 12.5 and t(' 7 ', None) == 7.0 and t('', 3.8) is None and t('0', '') == 0.0
    assert t('3.8', 3.8) == 3.8 and t('3,8', '3,8') == '3,8'                     # không sửa: giữ nguyên (kể cả chữ lạ)
    # 21/11/2026: dấu phẩy tự đổi — một dấu phẩy là phần thập phân; có cả hai dấu thì dấu sau cùng là phần thập phân
    assert (t('609,7', 3.8), t('1.234,5', 3.8), t('1,234.5', 3.8), t('1 234,5', 3.8)) == (609.7, 1234.5, 1234.5, 1234.5)
    for sai, cau in (('1,2,3', 'không phải số'), ('1.2.3', 'không phải số'), ('abc', 'không phải số'), ('-2', 'số từ 0'), ('nan', 'số từ 0')):
        with pytest.raises(ValueError, match=cau):
            t(sai, 3.8)


def test_lua_chon_loai_dat_ma_hay_chon_len_dau():
    """03/11/2026 (người dùng yêu cầu): mã hay dùng ở ô Z + AE của bảng lên đầu danh sách (sau ô trống), nhiều trước; bằng nhau theo thứ
    tự mã phổ biến; mã chưa dùng giữ thứ tự cũ; mã gõ tay viết thường đếm chung với chữ hoa; giá trị ghép đã dùng cũng được đưa lên."""
    ma = ra_soat.template_land_type_codes()
    rows = [_row('A#1', Z='ONT', AE='cln'), _row('A#2', Z='ONT', AE=''), _row('A#3', Z='LUC', AE='CLN'), _row('A#4', Z='ONT+CLN', AE='ONT')]
    dem = ra_soat.land_type_counts(rows)
    assert dem == {'ONT': 3, 'CLN': 2, 'LUC': 1, 'ONT+CLN': 1}
    ds = ra_soat.land_type_options('', ma, dem)
    assert ds[:7] == ['', 'ONT', 'CLN', 'LUC', 'ONT+CLN', 'ODT', 'LUK'] and len(ds) == len(set(ds)), ds[:8]
    assert ra_soat.land_type_options('ONT+CLN', ma, dem) == ds                                   # đã có trong danh sách: không chèn lại
    assert ra_soat.land_type_options('', ma, {}) == ra_soat.land_type_options('', ma)             # bảng chưa có loại đất: như cũ

def test_hang_form_phan_dat_ba_o_mot_hang():
    """Bố cục form (03/11/2026): mỗi ô dữ liệu đúng một lần; ô ngắn ba ô một hàng, ô dài 2/3 hàng cạnh một ô ngắn, số tờ / số thửa
    hai ô một hàng T U · V W (04/11/2026; trước bốn ô một hàng) — 11 hàng (trước hai ô một hàng — 13 hàng); phần đất cuối form — X cạnh
    AY, rồi Loại đất – Diện tích – Nguồn gốc mỗi loại một hàng ba ô."""
    hang = ra_soat.form_layout()
    cot = [c for h, _ in hang for c in h]
    form = [c for c, _ in review.DATA_COLUMNS if not c.startswith('_')]
    assert sorted(cot) == sorted(form) and len(cot) == len(set(cot))
    assert all(len(h) == len(tl) for h, tl in hang)
    assert hang[-4:] == [(('X', 'AY'), (2, 1)), (('Z', 'AA', 'AB'), (100, 116, 'stretch')), (('AE', 'AF', 'AG'), (100, 116, 'stretch')),
                         (('AJ', 'AK', 'AL'), (100, 116, 'stretch'))]          # loại đất 3 (cachnhap 05/11/2026)
    assert len(hang) == 12 and hang[0] == (('C', 'D', 'E'), (1, 1, 1)) and (('H', 'K'), (2, 1)) in hang
    assert (('I', 'J', 'AZ'), (1, 1, 1)) in hang and (('L', 'M', 'N'), (2, 1, 1)) in hang
    assert hang[6:8] == [(('T', 'U'), (1, 1)), (('V', 'W'), (1, 1))] and cot.index('I') + 1 == cot.index('J')     # C D I J cạnh nhau theo cặp


def test_gioi_tinh_radio():
    """Ô K · Giới tính (03/11/2026): radio Nam / Nữ — nhận giá trị viết khác kiểu; trống hay giá trị lạ → chưa chọn (trang giữ nguyên)."""
    assert ra_soat.GENDERS == ('Nam', 'Nữ') and ra_soat.GENDER_COLUMN == 'K'
    for v, vt in (('Nam', 0), (' nam ', 0), ('NAM', 0), ('Nữ', 1), ('NỮ', 1), ('Nu', 1), ('nữ', 1), ('', None), (None, None),
                  ('Khác', None), ('Nam/Nữ', None)):
        assert ra_soat.gender_index(v) == vt, v
    import unicodedata
    assert ra_soat.gender_index(unicodedata.normalize('NFD', 'Nữ')) == 1          # gõ dấu tổ hợp trong Excel


def test_chuan_loai_dat():
    """Giá trị ô chọn Loại đất → chuỗi ghi bảng (03/11/2026): chưa chọn → ''; gõ tay mã thường → chữ hoa; chữ khác giữ nguyên."""
    assert ra_soat.normalize_land_type(None) == '' and ra_soat.normalize_land_type('odt') == 'ODT' and ra_soat.normalize_land_type(' LUC ') == 'LUC'
    assert ra_soat.normalize_land_type('Đất ở') == 'Đất ở'
    assert ra_soat.row_changes(_row('A#1', Z=''), {'Z': ra_soat.normalize_land_type('')}, review.STATUS_PENDING, '') == {}


def test_doc_ngay_o_chu_dan_duoc_moi_nam():
    """Ô D / J là ô chữ (02/11/2026): dán / gõ nhiều dạng, mọi năm 1800–2100; sai thì ValueError có câu báo, không đoán."""
    import pytest
    for s in ('02/11/1935', '2/11/1935', '02-11-1935', '02.11.1935', '02 11 1935', '02111935', '1935-11-02', ' 02/11/1935 ',
              '1935/11/02', '1935-11-02 00:00:00', '1935-11-02T00:00', 'ngày 2 tháng 11 năm 1935', 'Ngày 02 tháng 11 năm 1935'):
        assert ra_soat.parse_date(s) == date(1935, 11, 2), s
    assert ra_soat.parse_date('') is None and ra_soat.parse_date(None) is None
    assert ra_soat.parse_date('01/01/1900') == date(1900, 1, 1)                 # date_input cũ không chọn được năm xa
    for s in ('1935', '31/02/1980', '02/11/35', 'abc', '01/01/1700'):
        with pytest.raises(ValueError):
            ra_soat.parse_date(s)


def test_doc_ngay_j_nhan_nam_sinh():
    """Ô J nhận cả năm sinh yyyy (GCN chỉ ghi năm, 03/11/2026); ô D vẫn phải đủ ngày."""
    import pytest
    assert ra_soat.parse_date('1974', year_only=True) == '1974' and ra_soat.parse_date('02/11/1974', year_only=True) == date(1974, 11, 2)
    with pytest.raises(ValueError, match='năm sinh'):
        ra_soat.parse_date('19', year_only=True)
    assert ra_soat.widget_value('J', '1974') == '1974' and ra_soat.widget_value('J', date(1974, 11, 2)) == '02/11/1974'
    assert ra_soat.widget_value('J', 'abc') == 'abc' and ra_soat.widget_value('D', 'abc') == ''      # J giữ chữ gõ tự do (10/11/2026)


def test_ngay_sinh_go_tu_do_khong_bao_gio_bao_loi():
    """Ô J gõ / dán tự do (10/11/2026, người dùng yêu cầu): ngày viết kiểu nào cũng thành date, năm trơn giữ năm, chữ khác giữ nguyên như
    gõ (NFC) — không ValueError; chữ như lúc hiện thì trả đúng giá trị cũ (không thành "sửa")."""
    import unicodedata
    f = ra_soat.birth_date_from_input
    for s in ('15/3/1965', '15-03-1965', '15.3.1965', '15 03 1965', '15031965', '1965-03-15', 'ngày 15 tháng 3 năm 1965', ' 15/03/1965 '):
        assert f(s, None) == date(1965, 3, 15), s
    assert f('1965', None) == '1965' and f('', date(1965, 3, 15)) is None and f(None, '1965') is None
    for s in ('khoảng 1960', '03/1965', '31/02/1980', '15/3/65'):
        assert f(s, None) == s, s
    assert f(unicodedata.normalize('NFD', 'khoảng 1960'), None) == 'khoảng 1960'
    cu = date(1974, 11, 2)
    assert f('02/11/1974', cu) is cu and f('1965', '1965') == '1965' and f('abc', 'abc') == 'abc'
    # → không có thay đổi khi người kiểm không động vào ô
    assert ra_soat.row_changes(_row('A#1', J='abc'), {'J': f(ra_soat.widget_value('J', 'abc'), 'abc')}, review.STATUS_PENDING, '') == {}


def test_o_lich_ngay_giu_nam_va_chu_cu():
    """Ô D / J là ô lịch (03/11/2026): ngay_cho_lich tách giá trị trong bảng thành (ngày, năm sinh trơn, chữ cũ không đọc được);
    ngay_tu_lich khi Lưu — chọn ngày thì ghi ngày; lịch trống mà giá trị cũ là năm trơn / chữ không đọc được (lịch không hiện được) thì
    giữ nguyên, giá trị cũ là ngày thì xóa ô. Ô "Chỉ năm" cạnh J bỏ cùng ngày theo yêu cầu người dùng."""
    from datetime import datetime
    d = date(1974, 11, 2)
    assert ra_soat.date_for_picker(d) == (d, '', '') and ra_soat.date_for_picker(datetime(1974, 11, 2, 0, 0)) == (d, '', '')
    assert ra_soat.date_for_picker('1965') == (None, '1965', '') and ra_soat.date_for_picker(1965) == (None, '1965', '')
    assert ra_soat.date_for_picker('2/11/1974') == (d, '', '') and ra_soat.date_for_picker('') == (None, '', '')
    assert ra_soat.date_for_picker('29/10/20l9') == (None, '', '29/10/20l9')                    # chữ OCR sai
    assert ra_soat.date_for_picker(date(1700, 1, 1)) == (None, '', '1700-01-01')                # ngoài NGAY_MIN..NGAY_MAX
    ngay, nam, sai = ra_soat.date_for_picker(d), ra_soat.date_for_picker('1965'), ra_soat.date_for_picker('29/10/20l9')
    assert ra_soat.date_from_picker(d, ngay) == d and ra_soat.date_from_picker(date(1975, 1, 1), ngay) == date(1975, 1, 1)
    assert ra_soat.date_from_picker(None, ngay) is None                                            # xóa ngày
    assert ra_soat.date_from_picker(None, nam) == '1965' and ra_soat.date_from_picker(d, nam) == d     # năm trơn giữ, chọn ngày thì thay
    assert ra_soat.date_from_picker(None, sai) == '29/10/20l9' and ra_soat.date_from_picker(d, sai) == d
    assert ra_soat.date_from_picker(None, ra_soat.date_for_picker('')) is None


def test_dong_chep():
    """Nút ➕ (02/11/2026): dòng mới chép mọi ô dữ liệu, cùng mã hồ sơ và ảnh (File GCN / GT), Chưa kiểm (ID dòng tay do
    review.update_review đặt)."""
    r = _row('A#1', W='12')
    moi = ra_soat.copied_row(r)
    assert {c: moi[c] for c, _ in review.DATA_COLUMNS} == {c: r[c] for c, _ in review.DATA_COLUMNS}
    assert (moi['_ma_ho_so'], moi['_trang_thai'], moi['_ghi_chu']) == ('A', review.STATUS_PENDING, 'Chép từ dòng A#1')
    assert (moi['_file_gcn'], moi['_file_gt']) == ('A-GCN.pdf', 'A-GT.pdf')
    tay = _row('A#tay1', _file_gcn='', _file_gt='')                      # chép từ dòng tay cũ (chưa ghi ảnh): lấy ảnh của hồ sơ
    assert ra_soat.copied_row(tay, [_row('B#1', _file_gcn='B.pdf'), r, tay])['_file_gcn'] == 'A-GCN.pdf'


def test_file_anh_dong_tay_lay_anh_ho_so():
    """Dòng tay không ghi File GCN / GT (thêm trước 02/11/2026) → ảnh của dòng đầu cùng hồ sơ có ghi; hồ sơ không dòng nào có → trống."""
    rows = [_row('B#1', _file_gcn='B-GCN.pdf', _file_gt=''), _row('A#1'), _row('A#tay1', _file_gcn='', _file_gt='')]
    assert ra_soat.image_files(rows[2], rows) == ('A-GCN.pdf', 'A-GT.pdf')
    assert ra_soat.image_files(rows[0], rows) == ('B-GCN.pdf', '')
    assert ra_soat.image_files(_row('C#tay1', _file_gcn='', _file_gt=''), rows) == ('', '')


def test_update_review_dong_tay_ghi_anh_va_giu_o_cong_thuc(tmp_path):
    """Dòng thêm tay ghi File GCN / File GT; ô công thức người kiểm gõ bằng Excel / LibreOffice ('=B2' ở cột C — bảng ocr_an_duc
    02/11/2026) giữ giá trị sau khi trang ghi bảng (openpyxl ghi lại công thức không kèm giá trị tính sẵn → đọc lại thành trống)."""
    import openpyxl
    p = tmp_path / 'ra_soat.xlsx'
    review.write_review(p, [_row('A#1', C='')], [], {'A': (1, 1)})
    wb = openpyxl.load_workbook(p)
    ws = wb[review.SHEET]
    hm = review._header_map(ws)
    ws.cell(2, hm[review.data_header('C', 'Số phát hành GCN')]).value = '=B2'
    wb.save(p)
    review.update_review(p, {}, new_rows=[{'_ma_ho_so': 'A', 'H': 'X', '_file_gcn': 'A-GCN.pdf', '_file_gt': 'A-GT.pdf'}])
    rows = review.read_review(p, full=True)
    assert [(r['_id'], r['C'], r['_file_gcn'], r['_file_gt']) for r in rows] == [('A#1', 'A', 'A-GCN.pdf', 'A-GT.pdf'),
                                                                               ('A#tay1', '', 'A-GCN.pdf', 'A-GT.pdf')]


def test_update_review_id_tay_sau_khi_xoa_khong_trung(tmp_path):
    """Xóa A#tay1 (nút 🗑) rồi thêm dòng: ID là tay3 (lớn nhất + 1), không trùng tay2 còn lại như cách đếm cũ."""
    p = tmp_path / 'ra_soat.xlsx'
    review.write_review(p, [_row('A#1')], [], {'A': (1, 1)})
    review.update_review(p, {}, new_rows=[{'_ma_ho_so': 'A', 'H': 'X'}, {'_ma_ho_so': 'A', 'H': 'Y'}])
    review.delete_review_row(p, 'A#tay1')
    review.update_review(p, {}, new_rows=[ra_soat.copied_row(next(r for r in review.read_review(p) if r['_id'] == 'A#1'))])
    rows = review.read_review(p)
    assert [r['_id'] for r in rows] == ['A#1', 'A#tay2', 'A#tay3']
    assert rows[2]['_trang_thai'] == review.STATUS_PENDING and rows[2]['J'] == date(1970, 1, 1) and rows[2]['C'] == 'AB 1'


def test_record_pages_and_jpeg_size(tmp_path):
    from PIL import Image
    (tmp_path / 'ho_so').mkdir()
    (tmp_path / 'ho_so' / 'A_1.json').write_text(json.dumps({'documents': [
        {'file': 'A 1-GCN.pdf', 'pages': [{'page': 1, 'rotation': 90, 'text': 'x', 'text_focus': None}, {'page': 2, 'text': 'y'}]},
        {'file': 'A 1-GT.pdf', 'pages': [{'page': 1, 'rotation': 0, 'text': 'z', 'text_focus': 'ngày 1'}]}]}), encoding='utf-8')
    pg = images.record_pages(images.record_json(tmp_path, 'A 1'))
    assert pg[('A 1-GCN.pdf', 1)] == {'rotation': 90, 'text': 'x', 'text_focus': ''}
    assert pg[('A 1-GCN.pdf', 2)]['rotation'] == 0 and pg[('A 1-GT.pdf', 1)]['text_focus'] == 'ngày 1'
    assert images.page_rotation(tmp_path, 'A 1', 'A 1-GCN.pdf', 1) == 90 and images.page_text(tmp_path, 'A 1', 'A 1-GT.pdf', 1) == 'z'
    assert images.page_rotation(tmp_path, 'KHONG', 'x.pdf', 1) == 0 and images.record_pages(tmp_path / 'khong.json') == {}
    p = tmp_path / 'a.png'
    Image.new('RGB', (60, 40), 'white').save(p)
    data = images.thumb_bytes(p, max_side=30, rotate=90)
    assert images.jpeg_size(data) == (20, 30)        # xoay 90° rồi thu về cạnh dài 30


def test_ly_do_khong_xoa_giu_dong_may_cuoi_va_dong_cho():
    """Nút 🗑 (02/11/2026): không xóa dòng máy đọc cuối cùng của hồ sơ (Bước 4 OCR lại sẽ thêm lại cả hồ sơ), dòng chờ <Mã>#0, dòng
    không ID; dòng máy đọc còn dòng khác của hồ sơ và dòng thêm tay xóa được."""
    rows = [_row('HS1#1'), _row('HS1#2'), _row('HS1#tay1'), _row('HS2#1'), _row('HS2#tay1'), _row('HS3#0')]
    assert ra_soat.delete_block_reason(rows, rows[0]) is None and ra_soat.delete_block_reason(rows, rows[2]) is None
    assert 'dòng máy đọc cuối cùng' in ra_soat.delete_block_reason(rows, rows[3])     # HS2#tay1 không tính là dòng máy đọc
    assert ra_soat.delete_block_reason(rows, rows[4]) is None
    assert 'dòng chờ' in ra_soat.delete_block_reason(rows, rows[5])
    assert 'không có ID' in ra_soat.delete_block_reason(rows, _row('', _ma_ho_so='HS9'))
    assert 'dòng máy đọc cuối cùng' in ra_soat.delete_block_reason(rows[1:], rows[1])


def test_dia_chi_cua_thon(dia_ban_tam, monkeypatch):
    """11/11/2026 (trang Nhập đơn tự điền ô địa chỉ theo thôn đang chọn ở thanh bên): địa chỉ 2 cấp của một thôn là đúng phần tử của
    dia_chi_thon; so tên không phân biệt hoa / thường, khoảng trắng; cả xã (''), thôn lạ, chưa có thon.json → ''."""
    cfg = dia_ban_tam
    assert ra_soat.hamlet_address('An Đức') == ''                                  # chưa có danh sách thôn
    cfg.save_villages(['An Đức', 'Chợ Sa'])
    monkeypatch.setattr(cfg, 'ADDRESS_2_LEVEL', {'t/p': {'xa_moi': 'Xã Mới', 'tinh_moi': 'Thành phố T'}})
    ds = ra_soat.hamlet_addresses()
    assert ra_soat.hamlet_address('Chợ Sa') == 'Thôn Chợ Sa, Xã Mới, Thành phố T' == ds[1]
    assert ra_soat.hamlet_address(' chợ  sa ', ds) == ds[1]
    assert [ra_soat.hamlet_address(x) for x in ('', None, 'Thôn Lạ')] == ['', '', '']
    monkeypatch.setattr(cfg, 'ADDRESS_2_LEVEL', {})
    assert ra_soat.hamlet_address('An Đức') == 'Thôn An Đức, p, t'


def test_lua_chon_o_chon_x_r_m_n(dia_ban_tam, monkeypatch):
    """07/11/2026, người dùng yêu cầu: X chọn địa chỉ theo thôn của địa bàn (2 cấp theo config.ADDRESS_2_LEVEL) hoặc địa chỉ đã có trong
    bảng (nhiều trước); R / M / N danh mục cố định; giá trị đang có ngoài danh mục (máy đọc "Tặng cho") đứng sau ô trống, không mất."""
    cfg = dia_ban_tam
    cfg.save_villages(['An Đức', 'Chợ Sa'])
    monkeypatch.setattr(cfg, 'ADDRESS_2_LEVEL', {'t/p': {'xa_moi': 'Xã Mới', 'tinh_moi': 'Tỉnh T'}})
    assert ra_soat.hamlet_addresses() == ['Thôn An Đức, Xã Mới, Tỉnh T', 'Thôn Chợ Sa, Xã Mới, Tỉnh T']
    rows = [{'X': 'Thôn A, Xã Mới, Tỉnh T'}, {'X': 'Thôn Chợ Sa, Xã Mới, Tỉnh T'}, {'X': 'Thôn Chợ Sa, Xã Mới, Tỉnh T'}, {'X': ''}, {}]
    goi_y = ra_soat.address_options(rows)
    # 21/11/2026: chỉ thôn mới của xã — chữ máy đọc đã có trong bảng ("Thôn A, …") không vào danh sách
    assert goi_y == ['Thôn An Đức, Xã Mới, Tỉnh T', 'Thôn Chợ Sa, Xã Mới, Tỉnh T']
    assert ra_soat.address_options(rows, []) == ['Thôn Chợ Sa, Xã Mới, Tỉnh T', 'Thôn A, Xã Mới, Tỉnh T']    # chưa có thôn: như cũ
    assert ra_soat.column_options('X', '', goi_y) == ['', *goi_y]
    assert ra_soat.column_options('X', 'Khác', goi_y) == ['', 'Khác', *goi_y]
    assert ra_soat.column_options('X', goi_y[1], goi_y) == ['', *goi_y]
    monkeypatch.setattr(cfg, 'ADDRESS_2_LEVEL', {})                                   # địa bàn không có cấu hình 2 cấp: tên địa bàn
    assert ra_soat.hamlet_addresses() == ['Thôn An Đức, p, t', 'Thôn Chợ Sa, p, t']
    assert ra_soat.column_options('R', '') == ['', 'Cho/ Tặng', 'Chuyển Nhượng', 'Thừa Kế']
    assert ra_soat.column_options('R', 'Tặng cho') == ['', 'Tặng cho', 'Cho/ Tặng', 'Chuyển Nhượng', 'Thừa Kế']
    assert ra_soat.column_options('M', 'Vợ chồng') == ['', 'Hộ gia đình', 'Vợ chồng', 'Đồng sử dụng', 'Cộng đồng dân cư', 'Tổ chức', 'Cá nhân']
    assert ra_soat.column_options('I', '012345678901') == ['', '012345678901', 'Chết']        # 22/11/2026: gõ số CCCD hoặc chọn Chết
    assert ra_soat.column_options('N', '') == ['', 'Cá nhân', 'Chủ hộ', 'Chồng', 'Vợ', 'Người đại diện', 'Thành viên']
    ng = ra_soat.column_options('AB', '')
    assert ng[1:3] == ['Công nhận QSDĐ như giao đất có thu tiền sử dụng đất', 'Công nhận QSDĐ như giao đất không thu tiền sử dụng đất']
    assert len(ng) == 5 and ng[3].startswith('Nhà nước công nhận') and ra_soat.column_options('AG', '') == ng == ra_soat.column_options('AL', '')
    assert set(ra_soat.FIXED_OPTIONS) == {'I', 'R', 'M', 'N', 'AB', 'AG', 'AL'} and not set(ra_soat.FIXED_OPTIONS) & set(ra_soat.LAND_TYPE_COLUMNS)


def test_vi_tri_o_theo_van_ban_ocr():
    """08/11/2026: bấm ô form → ảnh tới vị trí. OCR LLM không có tọa độ: vị trí dọc ước lượng theo thứ tự dòng văn bản trang (tâm dòng
    thứ i trong n dòng), trang ưu tiên theo _fields_src rồi GCN trước GT (K: GT trước). Giá trị khớp theo loại cột: số giấy tờ bỏ
    khoảng cách, tờ/thửa là từ riêng + từ khóa, ngày đủ ngày-tháng-năm hay chỉ năm, diện tích dấu , / ., mã loại đất theo tên."""
    gcn1 = ('1. Người sử dụng đất:\nÔng Trần Văn Giả, CCCD: 0123 4567 8901\n2. Thông tin thửa đất:\n'
            'a. Thửa đất số: 12; tờ bản đồ số: 5, b. Diện tích: 3573,2m²,\nc. Loại đất: Đất ở tại nông thôn 400,0m²\n'
            'e. Địa chỉ: thôn A, xã B\nLục Nam, ngày 13 tháng 03 năm 2025\nAA 000001')
    gcn2 = 'Số vào sổ cấp Giấy chứng nhận: CN 1959\n12\nONT 12 / 3573.2'
    gt = 'Số / No.: 012345678901\nHọ và tên / Full name:\nTRẦN VĂN GIẢ\nNgày sinh / Date of birth: 12/05/1970\nGiới tính / Sex: Nam Quốc tịch: Việt Nam'
    trang = [('g.pdf#1', 'gcn', gcn1), ('g.pdf#2', 'gcn', gcn2), ('t.pdf#1', 'gt', gt)]
    row = {'C': 'AA 000001', 'D': date(2025, 3, 13), 'E': 'CN 1959', 'H': 'Trần Văn Giả', 'I': '012345678901', 'J': '1970', 'K': 'Nam',
           'T': '5', 'U': '12', 'X': 'thôn A, xã B', 'Z': 'ONT', 'AA': 400.0, 'AF': 3573.2, 'AB': '', 'AE': None, 'O': 'Lê Thị Không Có'}
    vt = ra_soat.cell_positions(row, trang, {'H': 'g.pdf#1', 'O': 'g.pdf#2', 'AB': 'g.pdf#1'})
    assert vt['H'] == {'k': 'g.pdf#1', 'y': 0.188, 'dong': 'Ông Trần Văn Giả, CCCD: 0123 4567 8901'}       # dòng 2/8 → (1+.5)/8
    assert vt['I']['k'] == 'g.pdf#1' and vt['I']['y'] == 0.188              # GCN trước GT, chữ số bỏ khoảng cách
    assert vt['T']['dong'].startswith('a. Thửa đất số') and vt['U']['dong'] == vt['T']['dong']    # '12' có ở trang 2 nhưng không có từ khóa
    assert vt['D']['dong'] == 'Lục Nam, ngày 13 tháng 03 năm 2025' and vt['E']['k'] == 'g.pdf#2' and vt['E']['y'] == 0.167
    assert vt['J'] == {'k': 't.pdf#1', 'y': 0.7, 'dong': 'Ngày sinh / Date of birth: 12/05/1970'}          # chỉ năm
    assert vt['K']['k'] == 't.pdf#1' and 'Giới tính' in vt['K']['dong']     # 'nam' cũng có trong 'Việt Nam' / 'Lục Nam': từ khóa quyết
    assert vt['Z']['dong'].startswith('c. Loại đất') and vt['AA']['dong'] == vt['Z']['dong'] and vt['AF']['dong'].startswith('a. Thửa')
    assert vt['X']['dong'].startswith('e. Địa chỉ') and vt['C']['y'] == 0.938
    assert vt['O'] == {'k': 'g.pdf#2'} and vt['AB'] == {'k': 'g.pdf#1'}       # không tìm được dòng → chỉ sang trang đã đọc
    assert 'AE' not in vt and 'AK' not in vt
    # không có _fields_src (dòng tay / chép), không có văn bản: ô khớp vẫn tìm, ô không khớp bỏ
    assert ra_soat.cell_positions({'H': 'Trần Văn Giả', 'O': 'x'}, trang) == {'H': vt['H']}
    assert ra_soat.cell_positions(row, []) == {} and ra_soat.cell_positions(row, [('g.pdf#1', 'gcn', '')]) == {}
    g = ra_soat._fold
    assert ra_soat.value_matches_line('AA', 3573, g('3573,2m²')) is False and ra_soat.value_matches_line('AA', '400', g('400,0m²'))
    assert ra_soat.value_matches_line('D', '2025-03-13', g('13/3/2025')) and not ra_soat.value_matches_line('D', 'xx', g('2025'))
    assert ra_soat.value_matches_line('L', 'Thôn Bưởi, Đan Hội, Lục Nam', g('Nơi thường trú: Thôn Bưởi Đan Hội Lục Nam Bắc Giang'))
    # Trang GCN (quốc hiệu + mục "1."): phần đầu chiếm ~0,3 trang, chữ dày sau đó (0,025/dòng), phần dưới thưa → max với tỉ lệ dòng
    ds = [(d, g(d)) for d in ('CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM', 'Độc lập', 'GIẤY CHỨNG NHẬN', 'QUYỀN SỬ DỤNG ĐẤT',
                               '1. Người sử dụng đất:', 'Ông A', '2. Thửa đất:', 'a. Thửa đất số: 1', 'b', 'c', 'd', 'e', 'f', 'g',
                               'h', 'i', 'k', 'Lục Nam, ngày 1 tháng 2 năm 2025', 'AA 1', 'x')]
    assert ra_soat._estimated_y(ds, 5) == 0.325 and ra_soat._estimated_y(ds, 7) == 0.375 and ra_soat._estimated_y(ds, 2) == 0.125
    assert ra_soat._estimated_y(ds, 17) == 0.875 and ra_soat._estimated_y(ds, 19) == 0.97       # tỉ lệ dòng lớn hơn; chặn 0,97
    the = [(d, g(d)) for d in ('CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM', 'CĂN CƯỚC', 'Số: 1', 'Họ tên', 'Ngày sinh')]
    assert ra_soat._estimated_y(the, 4) == 0.9 and ra_soat._estimated_y([('a', 'a'), ('b', 'b')], 0) == 0.25     # thẻ: tỉ lệ dòng


def test_dia_chi_cua_phien(dia_ban_tam):
    """21/11/2026, người dùng: "mặc định làm ở phiên nào thì sẽ chọn thôn đấy" — phiên ocr_<thôn> / ddk_<thôn> → địa chỉ thôn đó;
    phiên khác, danh sách lệch → ''."""
    thon, ds = ['An Đức', '', 'Chợ Sa'], ['Thôn An Đức, X, T', 'Thôn Chợ Sa, X, T']
    assert ra_soat.session_address('ddk_an_duc', thon, ds) == ds[0]
    assert ra_soat.session_address('ocr_cho_sa', thon, ds) == ds[1]
    assert [ra_soat.session_address(m, thon, ds) for m in ('phien_2026-11-15', 'ocr_lien_phong', '')] == ['', '', '']
    assert ra_soat.session_address('ddk_an_duc', ['An Đức'], ds) == ''                           # lệch số thôn / địa chỉ


def test_dia_chi_cac_thon_phuong_goi_tdp():
    """Địa bàn là phường thì đơn vị dưới là tổ dân phố: gợi ý địa chỉ "TDP <tên>, Phường …"; xã vẫn "Thôn <tên>, Xã …" (28/11/2026)."""
    assert ra_soat.addresses_for_hamlets(['Minh Đức', '', 'Đức Liễn'], 'Phường Việt Yên', 'Thành phố Bắc Ninh') == [
        'TDP Minh Đức, Phường Việt Yên, Thành phố Bắc Ninh', 'TDP Đức Liễn, Phường Việt Yên, Thành phố Bắc Ninh']
    assert ra_soat.addresses_for_hamlets(['An Đức'], 'Xã Cẩm Lý', 'Thành phố Bắc Ninh') == ['Thôn An Đức, Xã Cẩm Lý, Thành phố Bắc Ninh']
