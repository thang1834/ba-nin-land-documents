"""Sinh ca biên và ca ngẫu nhiên cho lõi Rust bằng bản Python (dữ liệu bịa; trang giấy tờ lấy từ thu.json) — cách dùng, cách mã hóa ở ca.py.

    python -X utf8 rust/crates/loi/ca/sinh_ca.py            # → sinh.json, bang_dia_chi.json
    python -X utf8 rust/crates/loi/ca/sinh_ca.py loc        # bỏ khỏi thu.json ca phụ thuộc ngữ cảnh riêng của một test (chạy lại không ra như cũ)
"""

import json
import math
import random
import sys
import unicodedata
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ca as C  # noqa: E402

TEN = ['Nguyễn Văn A', 'ĐẶNG THỊ BÍCH', 'Đỗ  Thị\tHòa', 'Ông Trần Văn Khoẻ', 'bà: Lê Thị Thuỳ', 'Bà. Hoàng Thị Thúy', 'Ba Văn Ong', 'Quách Thị Oà',
       'Nguyễn Văn Ả', 'Phạm Ư', 'Nguyễn Hữu Sỉnh + Trần Thị B', 'Hộ ông Đinh Công C', 'Hoà', 'Hòa', 'hoá', 'ÒA', 'uỳnh', 'ùynh']
THON = ['Thôn Hố Trúc', 'TDP Bích Động 2026_2027_1.xlsx', 'TDP Dục Quang (1).xlsx', 'Thôn Trung_2.xlsx', 'TDP Hùng Lãm 1', 'Tổ 12', 'tổ 12.xlsx',
        '1.xlsx', '_.xlsx', 'Khu phố  3 (2) ', 'khu Đông', 'thôn', 'TỔ DÂN PHỐ SỐ 5 2025 2026 cuối.xlsm', '.xlsx', 'a.', 'a..b', 'con', 'CON.txt', 'COM1',
        'com¹', 'LPT9.a.b', 'COM10', '.', '..', 'a/b', 'a\\b', 'C:\\x', 'phien_2026-10-29', 'a\x01b', 'ten.', '___', '"x"', 'TỔ\n5_2']
MA = ['CV 300012', 'cv300012', 'Y900013', 'Đ 700024', 'đ700024', 'AA 00100007', 'CH00010', '00006 QSDĐ', 'H00011 / 4654 / QĐ-UBND', 'ch.0123q s',
      '1234 qſ', 'Q S', 'ABCD 12', 'AB-012', ' . ', 'CHUACOGIAY_07519_23_67', 'CHUACOGIAY_07519_23a_067B (2)', 'CHUACOGIAY_7519_23_67', 'DDK_CHUA_RO_x',
      'CHUACOGIAY_07519_23_67\n', ' CHUACOGIAY_07519_23_67  ', '012345678901', '123456789', '12345678901', '١٢٣٤٥٦٧٨٩٠١٢', '0240 8900 0023', '07519',
      '1234', '①②③④⑤', '07519 ', 'CV  300012', 'CV 300012..', ' CV:300012. ', 'a*b?c', 'COM1 2', '_ab1', '1' * 41, '1' * 40]
TO = ['', '0', '00', '047', '47', '47.0', '047.0', '-5.0', '-5', '1.00', '٠٤٧', '٤٧', '²', '0²', '²³', '12a', '152A', 'a12', '—', '99999', '100000', '70 ',
      '\u00a070\u00a0', '7\u20030', '232, 234-236; 240', '5-3', '1-600', '1–3', '3 - 5', 'x-y', '12,,13', ' ', '1-2-3', '007-010', 'A1,a1', '٣-٥',
      '1' * 19, '9' * 18 + '-' + '9' * 18, '47_12', '_', '47_', '47_12_3', '1_2', '-.0', '.0', '--7.0']
NGAY = ['02/11/1974', '2/1/1974', '31/02/2000', '29/2/2000', '29.2.1900', '1974-11-02', '1974-13-02', '1974-11-02 00:00:00', '1974/1/2T10:20', '02111974',
        '2 11 1974', ' 2 / 11 / 1974 ', '2-11-1974', 'ngày 2 tháng 11 năm 1974', 'NGÀY 02 THÁNG 11 NĂM 1974', 'ngay 2 thang 1 nam 1974', '1974', '1799',
        '2101', '1900', '2099', '01/01/1799', '01/01/2101', '00/00/0000', '1/1/0000', '٠٢/١١/١٩٧٤', '19٧٤', '1974 ', '31.12.2100', '1/2/19745', '02/11/74']
SO = ['86,3', '86.3', '1.751,1', '3,863.8', '1.410', '10.080', '0.123', '1.234.567', '1,234,567', '1,2,3', '1.2.3', ' 1 200,5 ', '1\u00a0200', '12,', ',5',
      '.5', '5.', 'inf', '-Infinity', 'nan', '1e5', '1_000', '1__0', '_1', '1_', '+5', '--5', '٣,٥', '0x10', '1e999', '1e', 'e1', '1.', '-', '+', '1 e5',
      '100000000000000000000', '0,1', '1,23456789012345678', '1_0.0_1', '1_.0', '.', '+.5', 'infinit', '1e+5', '1e_5']
DIA_CHI = ['Địa chỉ thửa đất: Thôn Triệu, xã Đan Hội, huyện Lục Nam, tỉnh Bắc Giang.', 'thường trú: thôn Bưởi - xã Đan Hội – Lục Nam - Bắc Giang',
           'Xóm Dưới, TDP Trung, thị trấn Bích Động, huyện Việt Yên, tỉnh Bắc Giang', 'TDP Dục Quang, TT. Bích Động (Nay là phường Việt Yên), Việt Yên, Bắc Giang',
           'Tổ dân phố Trung, phường Bích Động, thị xã Việt Yên, Tp Bắc Ninh', 'xã Quảng Minh, huyện Việt Yên, Bắc Giang', 'Thôn Giếng, xã Khám Lạng',
           'xã Đại Hội', 'Thôn Vũ Xá, xã Cẩm Lý', 'Thôn Vũ Trù Trại, xã Vũ Xá', 'Đan Hội, Vũ Xá', 'thôn Hố Trúc', 'Cẩm Lý',
           'Thôn Mỹ Sơn, Xã Cẩm Lý, Tỉnh Bắc Ninh', 'Thôn Triệu, xã Cẩm Lý', 'Thôn Trại Giữa, xã Cẩm Lý', 'Thôn Hoàng Lạt, xã Vũ Xá, Lục Nam',
           'xã Cẩm Lý, Thành phố Bắc Ninh', 'TDP Khả Lý, Phường Tự Lạn, TP. Bắc Ninh', 'Địa chỉ:', ':', 'a: b', 'x' * 41 + ': địa chỉ',
           'địa chỉ' + 'x' * 33 + ': y', 'địa chỉ' + 'x' * 34 + ': y', 'thị trấn Nếnh; phường Nếnh - xã Nếnh', ' , , ', '(ghi chú)', 'p. Nếnh', 'tt Nếnh',
           'Huyện Việt Yên, Việt Yên', 'thôn An Đức,xã Đan-Hội', 'phường ' + 'rất dài ' * 40, 'Số 5 - Khu 2 - Bích Động - Việt Yên - Bắc Giang',
           'Thôn: Triệu, Xã Đan Hội', 'làng. Triệu, xã Đan Hội', 'TỔ DÂN PHỐ Triệu, Đan Hội', 'Trung, Bích Động', 'Bích Động', 'Nếnh, Việt Yên, Bắc Giang']
DAT = ['ODT+CLN', 'ODT(100)+CLN(227.3)', 'odt', 'LUC', 'ONT;CLN', 'RT.S', 'Vườn', 'T', 'Đất ở (ONT)', 'Đất ở', 'Đất ở đô thị', 'Lúa nước', 'cây lâu năm',
       'thủy sản', 'ONT, từ 1993', '......', 'ABCDE', 'ONTa ODT', 'xODT', 'ODT\n(x)', '[không đọc được]', 'đất  ở.', 'bờ ao', 'a', 'ONT ', 'OTC (1)(2)\n(3)b',
       'ĐẤT ở …', '_ _', 'dat oa', 'lô đô thị', 'ＯＮＴ', 'o tai do thi', 'caylau nam']
NHAN = ['NguyÔn V¨n Dòng', 'xã', 'Phè', 'ï»¿ThÂ«n VÌ£ TrÃ¯', 'ï»¿ThÂ«n VÌ£ TrÃ¯ TrÂ¹i', 't∅nh B¾c Ninh', '§¬n v~ ∅ 5~', 'Ðào Ðường ạ', 'CÂ\ue001m',
        'cÃ\ue001a', '\ue000', '12/263.9', '263,9', '12', '123456', 'ONT+CLN', 'ONT+XYZ', 'ONT', 'ABC+', '/', '(9.7 m2)', '~', 'a~', '\x80\x81\x8d',
        'Nguyễn', '1.234', '9' * 7 + ',5', '٣', '٣.٥', 'Ô', '1²', 'x²', 'ÿ', 'Th«n', '\xad', '€ ‚ƒ', 'á\u0301', 'Ã¡', 'ï»¿', 'ï»¿ï»¿x', 'Ä‘áº¥t', 'áº¥', '₫ æ',
        ''.join(map(chr, range(0x80, 0x100))), 'Ă Ơ Ư đ ₫ \u0300\u0309\u0303\u0301\u0323'.encode().decode('cp1252', 'ignore')]
LA = ['', ' ', '\x1c\x1d\x1e\x1f', '\x1cA\x1f', 'a\x85b', 'a\u2028b\u3000', 'a\u200bb', 'a\ufeffb', '\u180e', 'A\nB\r\nC', 'ﬁ ﬃ', 'ß ẞ', 'İ I ı i', 'ΑΣ ΣΑΣ',
      'ſtraße', '\u212a \u212b', 'ǅ', '가 각', 'a\u0323\u0302', 'a\u0302\u0323', 'ậ', 'a\u0301\u0301', '\u0301a', '\u0340', '\u0344', '𝟘𝟙𝟚', '①', 'Ⅻ', '½', '_',
      'é' * 50, 'Đ' * 300, 'a ' * 200, 'x\u0300' * 100, '😀 á', 'đĐ', 'ð Ð', 'Ǝ', 'À-ỹ', 'ỸỹỲỳ', 'Ã S Boe', 'NGUYỄN Ã VĂN', "'\"", 'a\tb', '\u00a0a\u00a0', 'ả́', 'ᾼ', 'ŉ',
      '\u1dc4', 'क\u093f', '\u20dd', 'tdp Kẻ', '\u212ahu 5', 'ự' * 100]
GOC = [*TEN, *THON, *MA, *TO, *NGAY, *SO, *DIA_CHI, *DAT, *NHAN, *LA]
MOI = list(dict.fromkeys([*GOC, *(unicodedata.normalize('NFD', x) for x in GOC), *(x.upper() for x in TEN + DIA_CHI), *(f'  {x}\u00a0' for x in TEN + TO)]))

MOT_CHU = ('nfc', 'khong_dau', 'chuan_tdp', 'chuan_hoa_ten', 'tdp_tu_ten_file', 'ten_don_vi', 'loi_ma_phien', 'loi_don_vi', 'loi_ma_xa', 'chuan_to',
           'doc_day_to', 'khoa_ma_ho_so', 'chuan_hoa_ten_cot', 'strip_accents', 'fold', 'norm_name', 'parse_date', 'parse_area', 'clean_upper_name',
           'khoa_ky_hieu_cu', 'chuan_serial', 'khoa_dia_chi', 'bo_nhan', 'dia_chi_goc', 'dia_chi_chuan_hoa', 'la_cccd', 'la_cmnd', 'ngay', 'so_to_thua',
           'chuan_so_vao_so', 'khoa_dia_danh', 'la_ma_ddk', 'tach_ma', 'ma_tam', 'ma_loai_dat_don', 'ten_thu_muc_ho_so', 'ma_tu_thu_muc', 'nam_sinh',
           'norm_number_text', 'primary_land_code', 'get_land_category', 'khoa_sap', 'chu_chuan', 'chu_khong_dau', 'khong_dau_gon', 'khoa_sap_to_thua',
           'chuan_loai_dat', 'bang_ma', 'go_ma_kep', 'sua_ky_tu_thay')
CHI_CHUOI = {'chuan_serial', 'go_ma_kep', 'norm_name', 'parse_area', 'sua_ky_tu_thay', 'nam_sinh'}       # ca số: cầu PyO3 nhường bản Python
QUY_DOI_CAM_LY = {'xa_moi': 'Cẩm Lý', 'thon_xa_cu': {'An Đức': 'Đan Hội', 'Vũ Trù': 'Vũ Xá', 'Lạ': 'Không Có'},
                  'xa_cu': [{'ten': 'Cẩm Lý', 'to_tu': 1, 'to_den': 129, 'cong': 0}, {'ten': 'Vũ Xá', 'to_tu': 1, 'to_den': 47, 'cong': 129},
                            {'ten': 'Đan Hội', 'to_tu': 1, 'to_den': 74, 'cong': 176}]}
QUY_DOI_VIET_YEN = {'mac_dinh': [{'to_tu': 1, 'to_den': 54, 'cong': 100}, {'to_tu': 155, 'to_den': 400, 'cong': 0}]}
QUY_DOI_MINH_DUC = {'xa_moi': 'Việt Yên',
                    'xa_cu': [{'ten': 'Minh Đức', 'to_tu': 1, 'to_den': 95, 'cong': 230},
                              {'ten': 'Minh Đức', 'to_tu': 101, 'to_den': 106, 'cong': 225},
                              {'ten': 'Minh Đức', 'to_tu': 97, 'to_den': 97, 'cong': 0}]}
QUY_DOI_HAI_TEN = {'xa_cu': [*QUY_DOI_MINH_DUC['xa_cu'], {'ten': 'Bích Động', 'to_tu': 1, 'to_den': 155, 'cong': 0}]}
HAI_CAP_CAM_LY = {'xa_moi': 'Xã Cẩm Lý', 'tinh_moi': 'Thành phố Bắc Ninh', 'xa_cu': ['Cẩm Lý', 'Vũ Xá', 'Đan Hội'],
                  'thon_doi': {'Triệu': 'An Đức', 'Bưởi': 'An Đức', 'Hoàng Lạt': ['Vũ Xá', 'Hoàng Lạt']}}


def ca_chu(them, rd):
    for ten in MOT_CHU:
        for s in [*MOI, None, *(() if ten in CHI_CHUOI else (0, 7, 1965, -3, 47.0, 0.5, 1e16, 1e-5))]:
            them(ten, s)
    cap = [(rd.choice(MOI), rd.choice(MOI)) for _ in range(150)] + [(x, y) for x in TEN for y in TEN]
    cap += [('Nguyễn Văn Anh', 'Nguyễn Văn An'), ('Nguyễn Hữu', 'Nguyễn Hữu Chào'), ('NGUYEN VAN A', 'NGUYEN VAN B'), ('Lê A', 'Lê A B'), ('Lê Văn', 'Trần Lê Văn B')]
    cap += [('0123456789', '0123456780'), ('12 34', '1234'), ('12', '123'), ('', '1'), ('a', 'b'), ('١٢', '12'), (None, '1'), ('a a b', 'xa a a b c')]
    for x, y in cap:
        for ten in ('names_close', 'ten_cut', 'kieu_lech', 'digits_close'):
            them(ten, x, y)
    for s in NGAY + SO + LA + [None, 0]:
        them('doc_ngay', s, False)
        them('doc_ngay', s, True)
    for s in MOI:
        for md in (None, 'tcvn3', 'unicode'):
            them('tcvn3_sang_unicode', s, md)
        them('phan_loai_nhan', s, {'ONT', 'CLN', 'LUC'})
        them('tach_dong', [s, None, 'a/b'])
    for _ in range(80):
        them('giai_ma_texts', [{'level': rd.choice(['1', '2', None]), 'x': i, 'lines': [rd.choice(NHAN + [None]) for _ in range(rd.randint(0, 3))]}
                               for i in range(rd.randint(0, 6))])


def ca_to(them):
    for x in TO:
        for y in ('12', '0', '', ' 007 ', '3.0', None, 5):
            for ten in ('make_key', 'khoa_to_thua'):
                them(ten, x, y)
            them('c_tu_to_thua', '07519', x, y)
        for ma_xa in ('', ' 07519 '):
            them('c_tu_to_thua', ma_xa, x, '9')
        them('c_dong', '07519', x, '5', '8', x)
        them('c_dong', '07519', '5', x, '8', '9')
    for ds in [[], ['232', '234', '235', '236', '240'], ['5', '3', '4', 'A1', '5', 'b', 'A1'], ['007', '8'], ['', '1'], ['²'], ['٣', '4'], ['1' * 19]]:
        them('chuoi_day_to', ds)
    for ds in (['232', '234-236', 'x1'], ('1', 2, '2'), [], 5, ['a b', '?']):
        them('doc_day_to', ds)
    for dc in DIA_CHI + LA[:12] + [None]:
        them('xa_ngoai', dc, QUY_DOI_CAM_LY)
        for dv in (None, '', 'An Đức', 'AN ĐỨC', 'vũ trù', 'Lạ', 'Hố Trúc'):
            them('chon_xa_cu', dc, QUY_DOI_CAM_LY, dv)
            for t in ('5', '100', '231', '060', 'x', '²'):
                them('to_thua_bddc', t, ' 7 ', dc, QUY_DOI_CAM_LY, dv)
        for t in ('5', '54', '100', '130', '155', '500', None, '0', ''):
            them('to_thua_bddc', t, '7', dc, QUY_DOI_VIET_YEN, None)
        them('to_thua_bddc', '5', None, dc, None, 'An Đức')
        them('to_thua_bddc', '5', 0, dc, {}, None)
        for cfg in (None, HAI_CAP_CAM_LY, {**HAI_CAP_CAM_LY, 'thon_doi': {}}):
            them('hai_cap', dc, cfg, ['An Đức', 'Hố Trúc', 'Vũ Trù Trại', 'Trung Tâm'], {'my son': ['Liên Phong'], 'trai giua': ['Trung Tâm', 'Liên Phong']})
    for dc in ('Thôn Ngân Xuân, xã Minh Đức', 'Thôn Thiết Sơn, xã Minh Đức', 'Thôn X', ''):   # một xã cũ nhiều khoảng không giao nhau
        them('chon_xa_cu', dc, QUY_DOI_MINH_DUC, None)
        for t in ('50', '95', '96', '97', '101', '103', '106', '107', '200'):
            them('to_thua_bddc', t, '7', dc, QUY_DOI_MINH_DUC, None)
    for t in ('50', '103', '200'):
        them('to_thua_bddc', t, '7', '', QUY_DOI_HAI_TEN, None)
    to_thon = {'Vũ Xá': ['130', '131', '0132'], 'Hoàng Lạt': ['131', '133.0'], 'An Đức': [], 'Trung Tâm': ['5', 6]}
    thon_cu = {'Vũ Xá': {'Hoàng Lạt': ['2', '3'], 'Vũ Trù': ['1']}, 'Hoàng Lạt': {'Hoàng Lạt': ['3', '4']}, 'An Đức': {'Triệu': []}}
    them('thon_theo_to', to_thon)
    them('thon_theo_to', {})
    them('thon_cu_theo_thon_moi', to_thon, thon_cu)
    them('thon_cu_theo_thon_moi', {}, thon_cu)
    noi = C.lay_ham('thon_cu_theo_thon_moi')(to_thon, thon_cu)
    for cac in ([], ['Vũ Xá'], ['Hoàng Lạt'], ['Vũ Xá', 'Hoàng Lạt'], ['An Đức'], ['Trung Tâm']):
        for t3 in ('', '1', '2', '3', '4', '9'):
            for theo_cu in (False, True):
                them('thon_cua_thua', cac, t3, thon_cu, noi, theo_cu)
    for ds in ([], ['1', '2'], ['1', 'x', '2'], ['99'], ['²']):
        for to2 in ([], ['1', '2'], ['130', '131'], ['177', '130'], ['0130']):
            for qd in (None, {}, QUY_DOI_CAM_LY, QUY_DOI_VIET_YEN):
                them('xa_cu_cua_thon_cu', ds, to2, qd)


def ca_hinh(them, rd):
    """Đa giác và mạng đoạn giả quanh tọa độ VN-2000."""
    for _ in range(40):
        x0, y0 = rd.uniform(4e5, 5e5), rd.uniform(2.3e6, 2.4e6)
        pts = [(x0 + rd.uniform(-50, 50), y0 + rd.uniform(-50, 50)) for _ in range(rd.randint(3, 12))]
        for ten in ('dien_tich', 'tam', 'khung_bao'):
            them(ten, pts)
        for _ in range(4):
            them('diem_trong_da_giac', (x0 + rd.uniform(-60, 60), y0 + rd.uniform(-60, 60)), pts)
    for pts in ([(0, 0), (4, 0), (4, 2), (0, 2)], [(0.0, 0.0), (1.0, 1.0)], [(0.1, 0.1), (0.2, 0.2), (0.3, 0.3)], [(1.0, 2.0)], [(0.0, 0.0), (-0.0, 0.0)], []):
        for ten in ('dien_tich', 'tam', 'khung_bao'):
            them(ten, pts)
        them('diem_trong_da_giac', (1, 1), pts)
    for _ in range(45):
        x0, y0, o = rd.uniform(4e5, 4.1e5), rd.uniform(2.3e6, 2.31e6), rd.uniform(3, 30)
        k, lech = rd.randint(1, 4), rd.choice([0, 0.001, 0.03, 0.2])

        def r():
            return rd.uniform(-lech, lech)
        doan = [[(x0 + i * o + r(), y0 + r()), (x0 + i * o + r(), y0 + k * o + r())] for i in range(k + 1)]
        doan += [[(x0 + r(), y0 + j * o + r()), (x0 + k * o + r(), y0 + j * o + r())] for j in range(k + 1)]
        doan += [[(x0 + rd.uniform(0, k * o), y0 + rd.uniform(0, k * o)) for _ in range(rd.randint(1, 4))] for _ in range(rd.randint(0, 3))]
        doan += [list(doan[0]), []][:rd.randint(0, 2)]
        them('noi_dau_mut', doan)
        them('tach_giao_cat', doan)
        them('dung_da_giac', doan, False)
        them('dung_da_giac', doan, True)
    # đỉnh 25 cạnh, nhiều cạnh cùng hướng: thứ tự duyệt set của Python quyết định
    sao = [[(0.0, 0.0), (10.0 * math.cos(g / 4), 10.0 * math.sin(g / 4))] for g in range(25)] + [[(10.0 * math.cos(g / 4), 10.0 * math.sin(g / 4)) for g in range(26)]]
    sao += [[(0.0, 0.0), (5.0, 0.0)], [(0.0, 0.0), (10.0, 0.0)], [(5.0, 0.0), (5.0, 5.0)], [(10.0, 0.0), (5.0, 5.0)], [(5.0, 5.0), (0.0, 0.0)]]
    them('dung_da_giac', sao, False)
    them('dung_da_giac', sao, True)
    for lon in (float('inf'), float('nan')):
        them('dung_da_giac', [[(0.0, 0.0), (lon, 1.0)]], False)


# chèn vào chữ trang giả: ký tự ngoài ASCII, NFD, khoảng trắng lạ, nhãn và đoạn câu mà mẫu đọc giấy tờ tìm
CHEN = ['|', '\n', ' ', '\t', '.', ',', '1', '09', 'a\u0301', '²', '٣', 'Đ', 'ſ', 'ng', ':', '+', ' và ', '(', ')', '/', '-', '–', '\xa0', 'İ', 'Ông ', 'bà ',
        'số ', '[không đọc được]', ' | ', '\r', '\u2028', 'Sinh năm: 19', 'CCCD ', '\x1c', 'ﬁ', '\nTại: Xã B', '\nThôn A', 'Hộ gia đình: Ông ', ' cho ', 'tặng cho ',
        'Sơ đồ thửa đất\n32\n100,5\n', 'Số vào sổ cấp GCN: CH 00012\n', 'ngày 1 tháng 2 năm 2012', 'Thửa đất số: 5\n', 'Những thay đổi sau khi cấp\n']


# trang GCN giả thêm vào trang thu từ bộ test: (chữ trang, lượt đọc lại dòng viết tay)
GCN_MAU = [
    ('GIẤY CHỨNG NHẬN\nSố phát hành: CV 300012\nÔng: Nguyễn Văn Giả Sinh năm: 1962 CMND số 120000019\nĐịa chỉ thường trú: Thôn Triệu, xã Đan Hội\n'
     'Thửa đất số: 32; Tờ bản đồ số: 3\nDiện tích: 100,5 m²\nMục đích sử dụng: Đất ở tại nông thôn\nThời hạn sử dụng: Lâu dài\n'
     'Số vào sổ cấp GCN: CH 00012\nBắc Giang, ngày 02 tháng 11 năm 2012\nIII. Sơ đồ thửa đất\n33\n94.0\n128,5\n',
     'ngày 03 tháng 11 năm 2012\nSố vào sổ cấp GCN: CH 00013'),
    ('Thửa đất số: 1\nTờ bản đồ số: 2\nSố vào sổ cấp giấy chứng nhận QSDĐ số ...00006... QSDĐ/2136\n', 'Ngày .. 28. . tháng . . 10. năm .. 20 03\nvào sổ CN. 1.0.02'),
    ('CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\nHộ ông (bà): Tống Văn Tra + Vũ Thị Nháp và Lê Giả Sinh năm: 1954\nThôn Trung\nTại: Thị Trấn Bích Động\n'
     'Huyện Việt Yên\nTỉnh Bắc Giang\nĐược quyền sử dụng ( 1.407,4 ) m² đất\n'
     'Số tờ bản đồ | Số thửa | Diện tích (m²) | Mục đích sử dụng | Thời hạn sử dụng | Phần ghi thêm\n| | 300 | T | Lâu dài | Tờ 114 TH 59 + 60\n'
     '| | 12a | Vườn | Lâu dài |\nKiệu Đông 68 | - 32 | 40 | RT.S | 2043 |\nThôn Triệu | | 5 | XYZ | Lâu Dài |\nNgày 28 tháng [không đọc được] năm 2003', ''),
    ('c. Loại đất: Đất ở tại đô thị 300,0m²; Đất trồng cây lâu năm 256,1m²; Đất nuôi trồng thủy sản 20,0m²; Đất rừng 7,5m²\n'
     'd. Mục đích sử dụng: Đất ở đô thị (ODT): 100 m². Đất trồng cây lâu năm (CLN): 281 m².\nMảnh trích đo số 09-2016\nThửa đất số: 152a\n'
     'Hộ gia đình: Ông Lê Văn A Sinh ngày 02/11/1974 và vợ là Bà: Ngô Thị B CCCD: 0240 8900 0023\nĐịa chỉ thửa đất: Thôn Giếng, xã Khám Lạng.\n', ''),
    ('Ông Trịnh Văn Giả\nBà Lê Thị Mượn\nThửa đất số: 5\nNhững thay đổi sau khi cấp Giấy chứng nhận\n'
     '01/02/2015 Đính chính nội dung họ tên của ông Trịnh Văn Giả có sai sót, đính chính lại là: ông Trịnh Xuân Giả\n'
     '03/04/2016 Nội dung tên đệm, nay đính chính lại là Hoàng Thị Khác\n'
     '05/06/2017 Số giấy tờ của bà Lê Thị Mượn có sai sót, được đính chính lại là số giấy tờ: 037157000004\n'
     '07/08/2018 Tặng cho quyền sử dụng đất cho ông Trần Văn Nhận (SN 1980), CCCD số 024080000001, Địa chỉ thường trú: thôn Triệu, xã Đan Hội; theo hồ sơ 12\n'
     'Người được cấp Giấy chứng nhận không được sửa chữa\n', ''),
    ('Bà Lê Thị Mượn\nNhững thay đổi sau khi cấp\nChuyển nhượng cho ông Phạm Văn Mua, sinh năm 1975 | PHÓ GIÁM ĐỐC | và vợ là bà Vũ Thị Hà, địa chỉ tại thôn Bưởi\n'
     'Giảm diện tích 45 m2 do chuyển nhượng thửa 11 cho ông Đỗ Văn D. Diện tích còn lại 10\n', ''),
    ('Hộ bà Ngô Thị X\nNhững thay đổi sau khi cấp\n2/3/2010 Nay thuộc quyền sử dụng của ông Ngô Văn Y và bà Ngô Thị X do nhận thỏa thuận phân chia QSD đất chung\n', ''),
]


def pha(t, rd):
    """Chữ trang giả bị làm hỏng ngẫu nhiên."""
    for _ in range(rd.choice([1, 1, 2, 4])):
        k, i = rd.randrange(7), rd.randrange(len(t) + 1)
        j = min(len(t), i + rd.choice([1, 2, 5, 20, 80]))
        if k == 0:
            t = t[:i] + t[j:]
        elif k in (1, 2):
            t = t[:i] + rd.choice(CHEN) + t[i:]
        elif k == 3:
            t = t[:i] + t[i:j].swapcase() + t[j:]
        elif k == 4:
            d = t.split('\n')
            d.insert(rd.randrange(len(d) + 1), rd.choice(d))
            t = '\n'.join(d)
        elif k == 5:
            t = t[:i] + unicodedata.normalize('NFD', t[i:j]) + t[j:]
        else:
            t = t[:i] + ''.join(rd.sample(t[i:j], j - i)) + t[j:]
    return t


def ca_giay(them, rd):
    """Trang giấy tờ giả: lấy trang thu từ bộ test (thu.json) rồi làm hỏng chữ; chạy tiếp cả luồng tới dòng BIEU 01."""
    thu = json.loads((C.DAY / 'thu.json').read_text(encoding='utf-8'))
    goc = {ten: [C.giai_ma(v) for v, _ in thu[ten]] for ten in C.DOC_TRANG}

    goc['parse_gcn_pages'] += [[[{'file': 'a-GCN.pdf', 'page': 1, 'status': 'ok', 'text': t, **({'text_focus': f} if f else {})}], 'CV 300012'] for t, f in GCN_MAU]
    for v in goc['parse_gcn_pages'][-len(GCN_MAU):]:
        them('parse_gcn_pages', *v)
        them('build_rows', 'CV 300012', [], [], C.goi_goc('parse_gcn_pages', v), {'GCN': ['a.pdf']}, {}, {}, QUY_DOI_CAM_LY, None)

    def trang(d):
        d = {**d, 'text': pha(d.get('text', ''), rd)}
        if rd.random() < .7:
            d.pop('words', None), d.pop('offsets', None)
        if rd.random() < .15:
            d['alt'] = {'file': d['file'], 'page': d['page'], 'status': 'ok', 'text': pha(d['text'], rd)}
        if rd.random() < .2:
            d['text_focus'] = pha(d.get('text_focus') or d['text'][-300:], rd)
        return d

    def chep(v):
        return C.giai_ma(C.ma_hoa(v))

    def mot_gt():
        while True:
            d = trang(rd.choice(goc['parse_gt_page'])[0])
            the = C.goi_goc('parse_gt_page', [d])
            nam = [getattr((c.get('mrz') or {}).get('ngay_sinh'), 'year', 0) for c in the]
            if not any(1926 <= n <= 1960 for n in nam):          # năm sinh MRZ 2 số: kết quả tùy năm hiện tại
                return d, the

    def mot_gcn():
        ds, *con = rd.choice(goc['parse_gcn_pages'])
        return [[trang(d) for d in ds], *con]

    def dong(rows):
        for r in rows:
            r = {k: v for k, v in r.items() if k not in ('_issues', '_fields_src')}
            for k in rd.sample(['C', 'D', 'I', 'J', 'T', 'U', 'V', 'W', 'X', 'Z', 'AA', 'AB', 'AE', 'AF', 'AG', 'AZ', '_ma_ho_so'], 4):
                r[k] = rd.choice(['', None, '1962', '12a', 'ONT', 'x ', 100.5, 'CHUACOGIAY_07519_1_2', '012345678901', date(2005, 1, 2), '05/06/2011',
                                  'Nhà nước giao đất để quản lý', 'Thôn Triệu, xã Đan Hội', 0])
            for ten in ('la_dong_ddk', 'cot_bat_buoc', 'cot_giay_to', 'ly_do_xem_lai', 'classify'):
                them(ten, r)
            them('ap_dung_nguon_goc', r, rd.random() < .5)
            them('ap_dung_dia_chi_bddc', r, rd.choice(['', '07519']), rd.choice([None, QUY_DOI_CAM_LY, QUY_DOI_VIET_YEN]), rd.choice([None, 'An Đức']))

    for _ in range(170):
        v = mot_gcn()
        them('parse_gcn_pages', *v)
        them('loai_trang', v[0][0]['text'] if v[0] else '')
    for _ in range(90):
        d, _ = mot_gt()
        them('parse_gt_page', d)
        them('loai_trang', d['text'])
    for _ in range(45):
        ds, = rd.choice(goc['parse_don_pages'])
        them('parse_don_pages', [trang(d) for d in ds])
    for i in range(60):
        the = [c for _ in range(rd.randint(0, 3)) for c in mot_gt()[1]]
        if rd.random() < .4:
            the += chep(the[:1])
        them('merge_cards', the)
        nguoi, le = C.goi_goc('merge_cards', [chep(the)])
        files = {'GCN': ['a-GCN.pdf', 'b.pdf'][:rd.randint(0, 2)], 'GT': ['a-GT.pdf'], '_gt_pages': len(the)}
        if i % 3:
            cert = C.goi_goc('parse_gcn_pages', mot_gcn()) if rd.random() < .9 else None
            if cert and nguoi and cert['chu'] and rd.random() < .6:                 # cho thẻ khớp chủ
                nguoi[0]['ho_ten']['value'] = rd.choice(cert['chu'])['value'].upper()
            hc = {p['thuong_tru']['value']: {'X': 'Thôn An Đức, Xã Cẩm Lý', 'ok': rd.random() < .5, 'ly_do': 'địa chỉ không ghi thôn'} for p in nguoi}
            vao = ['CV 300012', nguoi, le, chep(cert), files, {'': '07519'}, hc, rd.choice([None, QUY_DOI_CAM_LY]), rd.choice([None, 'An Đức'])]
            ten = 'build_rows'
        else:
            don = C.goi_goc('parse_don_pages', [[trang(d) for d in rd.choice(goc['parse_don_pages'])[0]]])
            if nguoi and rd.random() < .6:
                don['ho_ten']['value'] = nguoi[0]['ho_ten']['value']
            vao, ten = ['CHUACOGIAY_07519_1_2', don, nguoi, le, files, rd.choice(['', '07519']), rd.choice(['', '2 / 1'])], 'build_rows_don'
            them('ma_tu_don', '07519', don)
        them(ten, *vao)
        dong(C.goi_goc(ten, chep(vao))[0])
    for ma in ('ONT', ' odt ', 'CLN', '', None, 5):
        for d in (None, '', date(2009, 12, 9), date(2009, 12, 10), '10/12/2009', '2009-12-09', '2009', 1999):
            them('nguon_goc', ma, d, False)
            them('nguon_goc', ma, d, True)
    # U+0345 (dấu rời, gấp hoa thường thành ι): không phải chữ với \b / \w của mẫu IGNORECASE (kiểm chéo 23/11/2026)
    for t in ('ͅcancuoc072415076', 'Họ và tên: NGUYỄN VĂN A nam sinhͅ: 1962\nCCCDͅ 012345678901'):
        them('parse_don_pages', [{'file': 'a.pdf', 'page': 1, 'status': 'ok', 'text': t}])


def chay(ten, vao):
    """[vào, ra] hoặc None khi bản Python không nhận đầu vào này, hay kết quả tùy hệ điều hành (đường dẫn kiểu Windows)."""
    if ten == 'tdp_tu_ten_file' and set(str(vao[0])) & {'\\', ':'} or 'pytest-of-' in json.dumps(vao):
        return None
    try:
        return [vao, C.ket_qua(C.goi_goc, ten, C.giai_ma(vao))]
    except Exception:  # noqa: BLE001 — TypeError, ZeroDivisionError…: không thành ca
        return None


def sinh():
    C._nap_duong()
    tdp, phuong = C._module('ocr.dia_chi').bang_tra()                        # bảng tra đi theo mã nguồn (data/templates/reference)
    bang = {'tdp': sorted([k, [list(x) for x in v]] for k, v in tdp.items()), 'phuong': sorted([k, sorted(map(list, v))] for k, v in phuong.items())}
    (C.DAY / 'bang_dia_chi.json').write_text(json.dumps(bang, ensure_ascii=False, indent=0) + '\n', encoding='utf-8', newline='\n')
    vao = {ten: {} for ten in C.HAM if ten not in C.HAM_UI}

    def them(ten, *a):
        v = C.ma_hoa(list(a))
        vao[ten][json.dumps(v)] = v
    rd = random.Random(20261122)
    ca_chu(them, rd)
    ca_to(them)
    ca_hinh(them, rd)
    ca_giay(them, rd)
    ra = {ten: [c for c in (chay(ten, v) for v in ds.values()) if c] for ten, ds in vao.items()}
    C.ghi_ca('sinh.json', ra)
    so = sum(map(len, ra.values()))
    print(f'sinh.json: {so} ca, {len(ra)} hàm; bỏ {sum(map(len, vao.values())) - so} đầu vào bản Python không nhận; '
          f'hàm không có ca: {[t for t in ra if not ra[t]]}')


def loc():
    C._nap_duong()
    loc_tep('thu.json')


def loc_tep(tep):
    cu = json.loads((C.DAY / tep).read_text(encoding='utf-8'))
    moi = {ten: [[v, kq] for v, kq in ds if (chay(ten, v) or [0, 0])[1] == kq] for ten, ds in cu.items()}
    for ten in cu:
        if len(cu[ten]) != len(moi[ten]):
            print(f'  {ten}: bỏ {len(cu[ten]) - len(moi[ten])} / {len(cu[ten])}')
    C.ghi_ca(tep, moi)
    print(f'{tep}: còn {sum(map(len, moi.values()))} ca')


if __name__ == '__main__':
    loc() if sys.argv[1:] == ['loc'] else sinh()
