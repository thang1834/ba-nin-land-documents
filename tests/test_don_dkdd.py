"""Đơn đăng ký đất đai chưa có GCN (05/11/2026): mã CHUACOGIAY_<mã xã>_<tờ>_<thửa>, nhận dạng trang, tách trường từ 3 mẫu Word,
dòng BIEU 01 (ocr/don_dkdd.py), đối chiếu sổ theo dõi, tách PDF — dữ liệu giả lập."""

from datetime import date

import openpyxl
import pytest
from PIL import Image

from ocr import don_dkdd, extract, review, validate
from test_cachnhap import _gt
from test_ocr_modules import CCCD_FRONT, page_from_text

MA_XA = '07519'
DON_DAT_O = """CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM
Độc lập - Tự do - Hạnh phúc
ĐƠN ĐĂNG KÝ ĐẤT ĐAI
Kính gửi: Ủy ban nhân dân xã Cẩm Lý
1. Người sử dụng đất, người quản lý đất:
a) Họ và tên (2): NGUYỄN VĂN GIẢ.
b) Giấy tờ nhân thân/pháp nhân (3): CCCD 012345678901.
c) Địa chỉ (4): Thôn An Đức, xã Cẩm Lý, tỉnh Bắc Ninh.
d) Điện thoại liên hệ (nếu có): 0912345678 Hộp thư điện tử (nếu có):
2. Thửa đất đăng ký:
a) Thửa đất số: 67; Tờ bản đồ số: 23
b) Địa chỉ (5): Thôn An Đức, xã Cẩm Lý, tỉnh Bắc Ninh.
c) Diện tích (6): 123,4 m²; sử dụng chung: ....... m²; sử dụng riêng: 123,4 m².
    Diện tích quản lý: 123,4 m²
d) Đang sử dụng/quản lý vào mục đích (7): Đất ở (ONT), từ thời điểm 1995
d) Thời hạn để nghị được sử dụng đất (8): Lâu dài
e) Nguồn gốc sử dụng đất (9): ..........................
3. Những giấy tờ nộp kèm theo :
(1) CCCD
Tôi/chúng tôi xin cam đoan nội dung kê khai trên đơn là đúng sự thật.
Cẩm Lý, ngày 05 tháng 11 năm 2026
Người kê khai
"""
DON_NHIEU_THUA = """ĐƠN ĐĂNG KÝ ĐẤT ĐAI
1. Người sử dụng đất, người quản lý đất:
a) Họ và tên (2): NGUYỄN VĂN GIẢ.
b) Giấy tờ nhân thân/pháp nhân (3): CCCD 012345678901.
c) Địa chỉ (4): Thôn An Đức, xã Cẩm Lý, tỉnh Bắc Ninh.
2. Thửa đất đăng ký:
    Tổng số thửa đất: 2.
DANH SÁCH CÁC THỬA ĐẤT
| STT | Thửa đất số | Tờ bản đồ số | Địa chỉ thửa đất | Diện tích (m²) | Mục đích sử dụng | Thời hạn | Nguồn gốc |
| (1) | (2) | (3) | (4) | (5) | (6) | (7) | (8) |
| 1 | 67 | 23 | Thôn An Đức, xã Cẩm Lý | 1.250,5 | LUC | đến 2043 | |
| 2 | 68 | 23 | Thôn An Đức, xã Cẩm Lý | 300 | BHK | | [không đọc được] |
"""
FILES = {'GCN': ['CHUACOGIAY_07519_23_67 - GCN.pdf'], 'GT': ['CHUACOGIAY_07519_23_67 - GT.pdf'], '_gt_pages': 2}


# ---------------------------------------------------------------- mã
def test_ma_ho_so_va_nhan_dang():
    assert don_dkdd.dossier_code('07519', '23', '67') == 'CHUACOGIAY_07519_23_67'
    assert don_dkdd.is_ddk_code('CHUACOGIAY_07519_23_67') and don_dkdd.is_ddk_code('CHUACOGIAY_07519_23_67 (2)')
    assert not don_dkdd.is_ddk_code('CHUACOGIAY_7519_23_67') and not don_dkdd.is_ddk_code('CV 300012') and not don_dkdd.is_ddk_code('')
    assert don_dkdd.split_code('CHUACOGIAY_07519_23_67 (2)') == ('07519', '23', '67') and don_dkdd.split_code('x') is None
    assert don_dkdd.temp_code('quét 01:/a') == 'DDK_CHUA_RO_quét 01a' and don_dkdd.temp_code('') == 'DDK_CHUA_RO_khong_ten'
    assert don_dkdd.is_ddk_row({'C': 'CHUACOGIAY_07519_23_67'}) and don_dkdd.is_ddk_row({'C': '', '_ma_ho_so': 'DDK_CHUA_RO_01'})
    assert don_dkdd.is_ddk_row({'_loai_ho_so': 'DDK'}) and not don_dkdd.is_ddk_row({'C': 'DH 123456', '_ma_ho_so': 'CV 300012'})
    assert don_dkdd.c_from_sheet_parcel('07519', '23', '67') == 'CHUACOGIAY_07519_23_67'
    assert don_dkdd.c_from_sheet_parcel('07519', '', '67') == '' and don_dkdd.c_from_sheet_parcel('', '23', '67') == ''
    assert don_dkdd.c_from_sheet_parcel('07519', '0', '67') == ''                   # tờ 0 không phải số tờ (validate.sheet_parcel_number)
    # 19/11/2026: C theo V/W (tờ / thửa BĐĐC); thiếu V hoặc W → theo T/U
    assert don_dkdd.c_row('07519', '135', '23', '5', '6') == 'CHUACOGIAY_07519_135_23'
    assert don_dkdd.c_row('07519', '135', '', '5', '6') == 'CHUACOGIAY_07519_5_6' == don_dkdd.c_row('07519', '—', '23', '5', '6')
    assert don_dkdd.c_row('07519', '', '', '', '6') == '' and don_dkdd.c_row('', '135', '23', '5', '6') == ''


def test_loai_trang():
    assert don_dkdd.page_type(DON_DAT_O) == 'DON' and don_dkdd.page_type('DANH SÁCH CÁC THỬA ĐẤT\n| 1 | 67 |') == 'DON'
    assert don_dkdd.page_type(CCCD_FRONT) == 'GT'
    assert don_dkdd.page_type('IDVNM0123456789012<<\nNGUYEN<<VAN<<A') == 'GT'
    assert don_dkdd.page_type('') == '' and don_dkdd.page_type('trang trắng') == ''


# ---------------------------------------------------------------- tách trường
def test_parse_don_mot_thua():
    don = don_dkdd.parse_application_pages([page_from_text(DON_DAT_O, file='01.pdf')])
    assert don['ho_ten']['value'] == 'NGUYỄN VĂN GIẢ' and don['so_cccd']['value'] == '012345678901'
    assert don['dia_chi_chu']['value'] == 'Thôn An Đức, xã Cẩm Lý, tỉnh Bắc Ninh' and don['dien_thoai']['value'] == '0912345678'
    assert len(don['thua']) == 1
    t = don['thua'][0]
    assert t['so_thua']['value'] == '67' and t['so_to']['value'] == '23' and t['dien_tich']['value'] == 123.4
    assert t['loai_dat']['value'] == 'ONT' and t['dia_chi']['value'] == 'Thôn An Đức, xã Cẩm Lý, tỉnh Bắc Ninh'
    assert t['thoi_han']['value'] == 'Lâu dài' and t['nguon_goc']['value'] == ''      # dòng kẻ chấm = trống
    assert don['thoi_diem']['value'] == '1995' and don['ngay_ky']['value'] == '05/11/2026'
    assert t['so_to']['src'] == {'file': '01.pdf', 'page': 1, 'bbox': None, 'conf': None} and don['issues'] == []


def test_parse_don_mau_pl01():
    """Ba mẫu Word theo mẫu đơn Phụ lục 01 (16/11/2026): họ tên kèm ", năm sinh: …", diện tích "X m²: sử dụng chung …", mục "đ) Thời
    hạn đề nghị", "từ thời điểm: …" — vẫn đọc đúng các trường; năm sinh để chấm (Bước 3) không lẫn vào họ tên."""
    pl01 = (DON_DAT_O.replace('NGUYỄN VĂN GIẢ.', 'NGUYỄN VĂN GIẢ, năm sinh: 1970.')
            .replace('123,4 m²; sử dụng chung: ....... m²', '123,4 m²: sử dụng chung: ……… m²')
            .replace('Diện tích quản lý: 123,4 m²', 'Diện tích quản lý: ……… m²')
            .replace('từ thời điểm 1995', 'từ thời điểm: 1995').replace('d) Thời hạn để nghị', 'đ) Thời hạn đề nghị'))
    for text in (pl01, pl01.replace('năm sinh: 1970', 'năm sinh: ………………')):
        don = don_dkdd.parse_application_pages([page_from_text(text, file='01.pdf')])
        t = don['thua'][0]
        assert don['ho_ten']['value'] == 'NGUYỄN VĂN GIẢ' and t['dien_tich']['value'] == 123.4 and t['loai_dat']['value'] == 'ONT'
        assert t['thoi_han']['value'] == 'Lâu dài' and don['thoi_diem']['value'] == '1995' and don['issues'] == []


def test_parse_don_nhieu_thua_bang_ong_va_bang_phang():
    don = don_dkdd.parse_application_pages([page_from_text(DON_NHIEU_THUA, file='01.pdf')])
    assert don['so_luong_thua']['value'] == 2 and len(don['thua']) == 2 and don['issues'] == []
    a, b = don['thua']
    assert (a['so_thua']['value'], a['so_to']['value'], a['dien_tich']['value'], a['loai_dat']['value'], a['thoi_han']['value']) == ('67', '23', 1250.5, 'LUC', 'đến 2043')
    assert (b['so_thua']['value'], b['so_to']['value'], b['dien_tich']['value'], b['loai_dat']['value']) == ('68', '23', 300.0, 'BHK')
    assert b['nguon_goc']['value'] == '[không đọc được]'
    # PDF có text layer: bảng in phẳng từng dòng; tổng số thửa lệch số hàng → ghi chú
    phang = DON_NHIEU_THUA.split('DANH SÁCH')[0].replace('Tổng số thửa đất: 2', 'Tổng số thửa đất: 3') + \
        'DANH SÁCH CÁC THỬA ĐẤT\nSTT Thửa Tờ Địa chỉ Diện tích Mục đích Thời hạn Nguồn gốc\n1 67 23 Thôn An Đức 1250.5 LUC\n2 68 23 Thôn An Đức 300 BHK đến 2043\n'
    don = don_dkdd.parse_application_pages([page_from_text(phang, file='01.pdf')])
    assert [t['so_thua']['value'] for t in don['thua']] == ['67', '68'] and don['thua'][1]['thoi_han']['value'] == 'đến 2043'
    assert any('tổng số thửa 3' in i and '2 hàng' in i for i in don['issues'])


def test_ma_loai_dat_ten_thuong_goi():
    """Đơn viết tay ghi tên thường gọi thay mã (An Đức 06/11/2026): "Đất ở" trần → ONT (đơn ở xã), "Lúa nước" → LUC, "cây lâu năm" → CLN;
    mã trong ngoặc / mã trần vẫn ưu tiên; dòng kẻ chấm và "[không đọc được]" → trống; tên lạ giữ nguyên văn."""
    for raw, ma in [('Đất ở', 'ONT'), ('Đất ở ..........', 'ONT'), ('Đất ở Đất ở', 'ONT'), ('Đất ở: Đất ở', 'ONT'), ('Đất ở ……………', 'ONT'),
                    ('Đất ở tại đô thị', 'ODT'), ('Lúa nước', 'LUC'), ('Đất trồng lúa nước còn lại', 'LUC'), ('cây lâu năm', 'CLN'),
                    ('nuôi trồng thủy sản', 'NTS'), ('Đất ở (ONT)', 'ONT'), ('..... CLN .....', 'CLN'), ('LUC, từ 1995', 'LUC'),
                    ('[không đọc được]', ''), ('...........', ''), ('', ''), ('Đất khác', 'Đất khác')]:
        assert don_dkdd.land_type_code(raw) == ma, raw


def test_parse_don_viet_tay_khong_dau_cham_phay_va_hai_so_to():
    """Đơn quét thật Cẩm Lý (06/11/2026): mục 2a là dòng kẻ chấm không có ";", "Tờ bản đồ" có khi thiếu chữ "số"; người kê khai ghi cả tờ cũ
    lẫn tờ BĐĐC ("56 232") → lấy số cuối kèm ghi chú; thửa ghi hai số → trống kèm ghi chú; tờ 4 chữ số → ghi chú."""
    def _don(dong):
        return don_dkdd.parse_application_pages([page_from_text(DON_DAT_O.replace('a) Thửa đất số: 67; Tờ bản đồ số: 23', dong), file='01.pdf')])
    d = _don('a) Thửa đất số: 118 Tờ bản đồ số: 228')
    assert (d['thua'][0]['so_thua']['value'], d['thua'][0]['so_to']['value']) == ('118', '228') and d['issues'] == []
    d = _don('a) Thửa đất số: ...... 467 ...... Tờ bản đồ số: ...... 56 232 ......')
    assert (d['thua'][0]['so_thua']['value'], d['thua'][0]['so_to']['value']) == ('467', '232')
    assert d['issues'] == ['Tờ bản đồ ghi nhiều số ("56 232"): lấy 232 (tờ BĐĐC), số trước là tờ cũ — đối chiếu ảnh']
    for dong in ('a) Thửa đất số: 98 ........ Tờ bản đồ số: 52. 228', 'a) Thửa đất số: 98 Tờ bản đồ số: Tờ 56, 228',
                 'a) Thửa đất số: 98 Tờ bản đồ số: 5[không đọc được] 228', 'a) Thửa đất số: 98 Tờ bản đồ số: 5X 228'):
        d = _don(dong)
        assert d['thua'][0]['so_to']['value'] == '228' and len(d['issues']) == 1 and 'lấy 228' in d['issues'][0], dong
    d = _don('a) Thửa đất số: 585 ........ Tờ bản đồ: 232')                  # thiếu chữ "số"
    assert (d['thua'][0]['so_thua']['value'], d['thua'][0]['so_to']['value']) == ('585', '232')
    d = _don('a) Thửa đất số: 550 546 Tờ bản đồ số: [không đọc được] 232')
    assert d['thua'][0]['so_thua']['value'] == '' and d['thua'][0]['so_to']['value'] == '232'
    assert d['issues'] == ['Thửa đất số ghi nhiều số ("550 546"): chưa rõ thửa nào — xem ảnh, điền U']
    d = _don('a) Thửa đất số: 140 Tờ bản đồ số: 6228')
    assert d['thua'][0]['so_to']['value'] == '6228' and d['issues'] == ['Số tờ 6228 có 4 chữ số: có thể là tờ cũ và tờ BĐĐC viết liền — đối chiếu ảnh, sửa T']
    d = _don('a) Thửa đất số: [không đọc được] Tờ bản đồ số: 232')
    assert d['thua'][0]['so_thua']['value'] == '' and d['thua'][0]['so_to']['value'] == '232' and d['issues'] == []
    assert don_dkdd._handwritten_number('', 'to') == ('', '') and don_dkdd._handwritten_number('.......', 'thua') == ('', '')


def test_parse_don_khong_doc_duoc_thua():
    don = don_dkdd.parse_application_pages([page_from_text('ĐƠN ĐĂNG KÝ ĐẤT ĐAI\na) Họ và tên (2): TRẦN B.\n', file='01.pdf')])
    assert don['thua'] == [] and any('Không đọc được thửa' in i for i in don['issues'])
    assert don_dkdd.parse_application_pages([])['issues'] == ['Không có trang đơn ĐKĐĐ đọc được']


# Đơn nhiều thửa người dân chỉ ghi số thửa, bỏ trống ô Tờ (đơn quét thật Chợ Sa 10/11/2026); hàng 3 ghi dấu "như trên"
DON_BO_TRONG_TO = DON_NHIEU_THUA.split('DANH SÁCH')[0].replace('Tổng số thửa đất: 2', 'Tổng số thửa đất: 3') + """DANH SÁCH CÁC THỬA ĐẤT
| Số thứ tự | Thửa đất số (nếu có) | Tờ bản đồ số (nếu có) | Địa chỉ thửa đất | Diện tích (m2) | Sử dụng vào mục đích | Thời hạn | Nguồn gốc |
| (1) | (2) | (3) | (4) | (5) | (6) | (7) | (8) |
| 1 | 219 | | Xứ đồng A | 769,7 | | | |
| 2 | 139 | 61 | Xứ đồng B | 2204,3 | LUC | | |
| 3 | 74 | " | Xứ đồng B | 1734,7 | | | |
| 4 | | | | | | | |
"""


def test_parse_don_bang_bo_trong_to_van_giu_hang():
    don = don_dkdd.parse_application_pages([page_from_text(DON_BO_TRONG_TO, file='01.pdf')])
    assert [(t['so_thua']['value'], t['so_to']['value']) for t in don['thua']] == [('219', ''), ('139', '61'), ('74', '')]
    assert [t['dien_tich']['value'] for t in don['thua']] == [769.7, 2204.3, 1734.7] and don['thua'][2]['so_to']['raw'] == '"'
    assert don['issues'] == []                                  # tổng số thửa 3 = 3 hàng; không còn "Không đọc được thửa"
    # mã hồ sơ: thửa đầu có đủ tờ + thửa, không phải hàng đầu
    assert don_dkdd.code_from_application(MA_XA, don) == 'CHUACOGIAY_07519_61_139'
    chi_thua = don_dkdd.parse_application_pages([page_from_text(DON_BO_TRONG_TO.replace('| 139 | 61 |', '| 139 | |'), file='01.pdf')])
    assert len(chi_thua['thua']) == 3 and don_dkdd.code_from_application(MA_XA, chi_thua) == ''      # không thửa nào đủ → Bước 4 đặt mã tạm
    assert don_dkdd.code_from_application(MA_XA, _don()) == 'CHUACOGIAY_07519_23_67' and don_dkdd.code_from_application('', _don()) == ''


# ---------------------------------------------------------------- dòng BIEU 01
def _don(text=DON_DAT_O):
    return don_dkdd.parse_application_pages([page_from_text(text, file='CHUACOGIAY_07519_23_67 - GCN.pdf')])


def test_build_rows_don_khop_cccd():
    persons = _gt(('NGUYỄN VĂN GIẢ', '012345678901', '02/11/1974', 'Nam', 'Thôn C\nXã D, Tỉnh E'))
    rows, issues = don_dkdd.build_application_rows('CHUACOGIAY_07519_23_67', _don(), persons, [], FILES, MA_XA)
    assert len(rows) == 1 and issues == []
    r = rows[0]
    assert r['C'] == 'CHUACOGIAY_07519_23_67' and r['B'] == '07519' and r['D'] == '' and r['E'] == ''
    assert r['H'] == 'NGUYỄN VĂN GIẢ' and r['I'] == '012345678901' and r['J'] == date(1974, 11, 2) and r['K'] == 'Nam'
    assert r['L'] == 'Thôn C, Xã D, Tỉnh E' and r['M'] == r['N'] == 'Cá nhân'
    assert (r['T'], r['U'], r['V'], r['W']) == ('23', '67', '', '')
    assert r['X'] == 'Thôn An Đức, xã Cẩm Lý, tỉnh Bắc Ninh' and r['Z'] == 'ONT' and r['AA'] == 123.4
    assert r['AB'] == 'Nhà nước công nhận quyền sử dụng đất như Nhà nước giao đất có thu tiền sử dụng đất'   # đơn không ghi: sổ hồng × ONT (21/11/2026)
    assert r['AY'] == 'Loại 5' and r['_loai_ho_so'] == 'DDK' and r['_rel'] == don_dkdd.REL_MATCH and r['_thoi_han'] == 'Lâu dài'
    assert r['_file_gcn'] == FILES['GCN'][0] and r['_file_gt'] == FILES['GT'][0] and r['_so_trang'] == '1 / 2'
    assert r['_issues'] == [] and r['_fields_src']['T']['page'] == 1
    assert don_dkdd.is_ddk_row(r) and validate.classify(r).startswith('Đủ') and review.warning_level(r) == ''


def test_build_rows_don_lech_ten_va_thieu_cccd():
    persons = _gt(('TRẦN VĂN KHÁC', '999999999999', '02/11/1974', 'Nam', 'Thôn C\nXã D, Tỉnh E'))
    rows, _ = don_dkdd.build_application_rows('CHUACOGIAY_07519_23_67', _don(), persons, [], FILES, MA_XA)
    r = rows[0]
    assert r['H'] == 'TRẦN VĂN KHÁC' and r['I'] == '999999999999' and r['_rel'] == don_dkdd.REL_MISMATCH
    assert any('khác thẻ CCCD' in i for i in r['_issues']) and any('khác thẻ 999999999999' in i for i in r['_issues'])
    assert review.warning_level(r) == 'xanh'
    # không có thẻ: H/I theo đơn, hàng đỏ vì thiếu file GT
    rows, issues = don_dkdd.build_application_rows('CHUACOGIAY_07519_23_67', _don(), [], [], {'GCN': ['a'], 'GT': [], '_gt_pages': 0}, MA_XA)
    r = rows[0]
    assert r['H'] == 'NGUYỄN VĂN GIẢ' and r['I'] == '012345678901' and r['J'] == '' and r['_rel'] == don_dkdd.REL_MISSING_ID_DOC
    assert any('Không có thẻ CCCD' in i for i in issues) and review.warning_level(r) == 'do'
    assert validate.classify(r) == 'Thiếu J'


def test_build_rows_don_nhieu_thua_moi_thua_mot_dong():
    persons = _gt(('NGUYỄN VĂN GIẢ', '012345678901', '02/11/1974', 'Nam', 'Thôn C\nXã D, Tỉnh E'))
    rows, _ = don_dkdd.build_application_rows('CHUACOGIAY_07519_23_67', _don(DON_NHIEU_THUA), persons, [], FILES, MA_XA)
    assert [r['C'] for r in rows] == ['CHUACOGIAY_07519_23_67', 'CHUACOGIAY_07519_23_68']
    assert [(r['T'], r['U'], r['Z'], r['AA']) for r in rows] == [('23', '67', 'LUC', 1250.5), ('23', '68', 'BHK', 300.0)]
    assert all(r['_ma_ho_so'] == 'CHUACOGIAY_07519_23_67' and r['H'] == 'NGUYỄN VĂN GIẢ' for r in rows)


def test_build_rows_don_bo_trong_to_moi_thua_van_mot_dong():
    persons = _gt(('NGUYỄN VĂN GIẢ', '012345678901', '02/11/1974', 'Nam', 'Thôn C\nXã D, Tỉnh E'))
    rows, _ = don_dkdd.build_application_rows('CHUACOGIAY_07519_61_139', _don(DON_BO_TRONG_TO), persons, [], FILES, MA_XA)
    assert [(r['T'], r['U'], r['C'], r['AA']) for r in rows] == [('', '219', '', 769.7), ('61', '139', 'CHUACOGIAY_07519_61_139', 2204.3),
                                                               ('', '74', '', 1734.7)]
    bo_trong = [[i for i in r['_issues'] if 'bỏ trống tờ bản đồ' in i] for r in rows]
    assert bo_trong[0] == ['Đơn bỏ trống tờ bản đồ của thửa 219: tra bản đồ theo số thửa và địa chỉ thửa, điền T (C tự tính khi Lưu)']
    assert bo_trong[1] == [] and bo_trong[2] == []              # hàng 3 ghi dấu "như trên": ghi chú "Cột T: đơn ghi…" sẵn có
    assert any(i.startswith('Cột T: đơn ghi """') for i in rows[2]['_issues'])
    assert validate.classify(rows[0]) == 'Thiếu C, T' and review.warning_level(rows[0]) == 'vang'     # đỏ chỉ khi trống cả C, T, U


def test_build_rows_don_chua_ro_to_thua(monkeypatch, tmp_path):
    import config
    monkeypatch.setattr(config, 'LOCALITY', 'bac_ninh/cam_ly')
    monkeypatch.setattr(config, 'LOCALITY_PATH', tmp_path / 'dia_ban.json', raising=False)
    persons = _gt(('NGUYỄN VĂN GIẢ', '012345678901', '02/11/1974', 'Nam', 'Thôn C\nXã D, Tỉnh E'))
    don = don_dkdd.parse_application_pages([page_from_text('ĐƠN ĐĂNG KÝ ĐẤT ĐAI\na) Họ và tên (2): NGUYỄN VĂN GIẢ.\n', file='x.pdf')])
    rows, _ = don_dkdd.build_application_rows('DDK_CHUA_RO_01', don, persons, [], FILES, MA_XA)
    r = rows[0]
    assert r['C'] == '' and r['T'] == '' and r['U'] == '' and r['H'] == 'NGUYỄN VĂN GIẢ'
    assert any('Chưa có mã CHUACOGIAY' in i for i in r['_issues']) and validate.classify(r) == 'Thiếu C, T, U'
    assert review.warning_level(r) == 'do' and don_dkdd.is_ddk_row(r)
    # người kiểm điền T/U → C tự tính (Bước 5 / trang Rà soát gọi ap_dung_dia_chi_bddc)
    r['T'], r['U'] = '5', '12'
    validate.apply_bddc_address(r)
    assert r['C'] == 'CHUACOGIAY_07519_5_12' and (r['V'], r['W']) == ('5', '12') and r['B'] == '07519'   # V/W = T/U (21/11/2026)


# ---------------------------------------------------------------- nhánh đơn trong validate / review
def test_dong_don_khong_doi_thieu_d_va_khong_quy_doi_to(monkeypatch, tmp_path):
    import config
    r = {'C': 'CHUACOGIAY_07519_23_67', 'D': '', 'E': '', 'H': 'A', 'I': '012345678901', 'J': date(1974, 11, 2), 'T': '23', 'U': '67',
         'V': '', 'W': '', 'X': 'Thôn An Đức', 'Z': 'ONT', 'AA': 100.0, '_ma_ho_so': 'CHUACOGIAY_07519_23_67', '_file_gcn': 'a', '_file_gt': 'b',
         '_issues': [], '_rel': don_dkdd.REL_MATCH}
    assert validate.classify(r) == 'Đủ C, I, J, T, U' and validate.review_reason(r) == []
    assert 'D' not in review.yellow_cell(r) and review.warning_level(r) == ''
    monkeypatch.setattr(config, 'LOCALITY', 'bac_ninh/cam_ly')
    monkeypatch.setattr(config, 'LOCALITY_PATH', tmp_path / 'dia_ban.json', raising=False)
    validate.apply_bddc_address(dict(r))
    r2 = validate.apply_bddc_address(dict(r, T='5', U='12'))
    assert (r2['C'], r2['V'], r2['W'], r2['B']) == ('CHUACOGIAY_07519_5_12', '5', '12', '07519')   # không quy đổi tờ: V/W chép đúng T/U (21/11/2026)
    g = {'C': 'DH 1', 'D': '', 'H': 'A', 'I': '1', 'J': '', 'T': '5', 'U': '12', 'V': '', 'W': '', 'X': 'x', '_ma_ho_so': 'DH 1', '_issues': []}
    assert validate.classify(g) == 'Thiếu D, J'                                             # dòng GCN giữ quy tắc cũ


# ---------------------------------------------------------------- sổ theo dõi
def test_doi_chieu_so(tmp_path):
    so = tmp_path / 'THEO_DOI_GCN.xlsx'
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'THEO DÕI'
    ws.append(['Mã tờ-thửa', 'Số tờ bản đồ', 'Số thứ tự thửa đất', 'Chủ sử dụng xác minh', 'Số CCCD'])
    ws.append(['23_67', '23', '67', 'Nguyễn Văn Giả', '012345678901'])
    ws.append(['23_68', '23', '68', 'Trần Khác', ''])
    wb.save(so)
    rows = [{'T': '23', 'U': '67', 'H': 'NGUYỄN VĂN GIẢ', 'I': '012345678901', '_rel': don_dkdd.REL_MATCH, '_issues': []},
            {'T': '23', 'U': '68', 'H': 'NGUYỄN VĂN GIẢ', 'I': '012345678901', '_rel': don_dkdd.REL_MATCH, '_issues': []},
            {'T': '9', 'U': '9', 'H': 'X', 'I': '', '_rel': '', '_issues': []},
            {'T': '', 'U': '', 'H': 'X', 'I': '', '_rel': '', '_issues': []}]
    assert don_dkdd.compare_register(rows, so) == 1
    assert rows[0]['_rel'].endswith('khớp sổ theo dõi') and rows[0]['_issues'] == []
    assert any('lệch sổ theo dõi' in i and 'Trần Khác' in i for i in rows[1]['_issues'])
    assert any('không có trong sổ theo dõi' in i for i in rows[2]['_issues']) and rows[3]['_issues'] == []
    assert don_dkdd.compare_register(rows, tmp_path / 'khong_co.xlsx') == 0


def test_doi_chieu_so_doc_so_mot_lan(tmp_path, monkeypatch):
    """Một lượt Bước 4 nhiều hồ sơ đơn chỉ đọc sổ theo dõi một lần (trước 11/11/2026 đọc lại cả sổ ~20 s cho MỖI hồ sơ); sổ đổi (mtime /
    cỡ) thì đọc lại."""
    so = tmp_path / 'THEO_DOI_GCN.xlsx'

    def ghi(chu):
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = 'THEO DÕI'
        ws.append(['Số tờ bản đồ', 'Số thứ tự thửa đất', 'Chủ sử dụng xác minh'])
        ws.append(['23', '67', chu])
        wb.save(so)
    ghi('Nguyễn Văn Giả')
    goc, dem = don_dkdd._read_register_rows, []
    monkeypatch.setattr(don_dkdd, '_read_register_rows', lambda p: dem.append(1) or goc(p))
    monkeypatch.setattr(don_dkdd, '_REGISTER_CACHE', {})

    def dong():
        return [{'T': '23', 'U': '67', 'H': 'NGUYỄN VĂN GIẢ', 'I': '', '_rel': '', '_issues': []}]
    for _ in range(3):
        assert don_dkdd.compare_register(dong(), so) == 1
    assert len(dem) == 1
    ghi('Trần Văn Khác Hẳn')                                  # sổ đổi giữa lượt (Bước 2 / ghi nền) → đọc lại
    r = dong()
    assert don_dkdd.compare_register(r, so) == 0 and len(dem) == 2
    assert any('lệch sổ theo dõi' in i for i in r[0]['_issues'])


def test_chi_muc_so_gia_tri_nhu_pandas(tmp_path, monkeypatch):
    """_chi_muc_so đọc bằng đường nhanh (excel_io.row_nhanh) nhưng giá trị phải như pandas read_excel(dtype=str).fillna('') nó dùng
    trước 12/11/2026: ô số 23 / 67.0 → '23' / '67', ô trống → '', tiêu đề gõ dấu tổ hợp → NFC; thiếu cột thửa hoặc mất sheet → None."""
    import unicodedata

    import pandas as pd
    monkeypatch.setattr(don_dkdd, '_REGISTER_CACHE', {})
    so = tmp_path / 'so.xlsx'
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'THEO DÕI'
    ws.append([unicodedata.normalize('NFD', 'Số tờ bản đồ'), 'Số thứ tự thửa đất', 'Chủ sử dụng xác minh', 'Ghi chú'])
    ws.append([23, 67.0, 'Nguyễn Văn Giả', 'x'])
    ws.append(['023', '0068', None, None])
    ws.append([24.5, 1, '  Trần  Thị Giả ', None])
    ws.append([None, None, 'dòng không có tờ thửa', None])
    wb.save(so)
    moi = don_dkdd._register_index(so)
    df = pd.read_excel(so, sheet_name='THEO DÕI', dtype=str).fillna('')
    df = df.rename(columns={c: unicodedata.normalize('NFC', str(c)) for c in df.columns})
    cu = {}
    for r in df.to_dict('records'):
        cu.setdefault(don_dkdd._register_key(r['Số tờ bản đồ'], r['Số thứ tự thửa đất']), {c: r[c] for c in don_dkdd._NUMBER_COLUMNS if c in r})
    assert moi == cu and len(moi) == 4
    assert moi[('23', '67')]['Chủ sử dụng xác minh'] == 'Nguyễn Văn Giả' and ('23', '68') in moi and ('24.5', '1') in moi
    ws.delete_cols(2)
    wb.save(so)
    assert don_dkdd._register_index(so) is None                   # thiếu cột Số thứ tự thửa đất
    ws.title = 'Sheet khác'
    wb.save(so)
    assert don_dkdd._register_index(so) is None                   # mất sheet THEO DÕI


# ---------------------------------------------------------------- tách PDF
def test_ghi_pdf_trang(tmp_path):
    from pypdf import PdfReader
    src = tmp_path / 'quet.pdf'
    imgs = [Image.new('RGB', (120, 80), c) for c in ('white', 'red', 'blue')]
    imgs[0].save(src, save_all=True, append_images=imgs[1:])
    assert don_dkdd.write_page_pdf([(src, 1), (src, 3)], tmp_path / 'ra' / 'X - GCN.pdf') == 2
    assert don_dkdd.write_page_pdf([(src, 2)], tmp_path / 'ra' / 'X - GT.pdf') == 1
    assert len(PdfReader(str(tmp_path / 'ra' / 'X - GCN.pdf')).pages) == 2 and len(PdfReader(str(tmp_path / 'ra' / 'X - GT.pdf')).pages) == 1
