"""Sinh đầu vào ngẫu nhiên, so bản Python với lõi Rust (module `banin_loi`) — PC-6 (b), docs/ke-hoach-cai-thien.md. Dữ liệu giả.

Bộ ca chuẩn (rust/crates/loi/ca/*.json, tests/test_loi_rust.py) là ảnh chụp cố định; ở đây mỗi lượt sinh đầu vào MỚI theo hạt giống cố
định: chữ Việt dựng sẵn / tổ hợp (NFC, NFD, NFKC), hoa thường, khoảng trắng lạ, chữ số Unicode, ký tự điều khiển, byte TCVN3, chuỗi rất
dài, rỗng, mã GCN / mã hồ sơ / ngày / tờ–thửa / diện tích có cấu trúc rồi làm hỏng. Hai bản phải ra cùng kết quả (so cả kiểu: 1 khác
1.0 khác True, -0.0 khác 0.0, thứ tự khóa dict), cùng câu ValueError (và ô của lỗi); bản Rust được nhường bản Python (TypeError,
UnicodeEncodeError, KhongChac — scripts/loi_rust.py) nhưng không được hoảng (PanicException). Ca lệch được thu gọn (bỏ dần ký tự)
trước khi báo.

Bộ sinh tự viết (không dùng hypothesis): không thêm thư viện, ca lặp lại được theo hạt, sinh theo miền (mã GCN, ngày…) dễ hơn.
  BANIN_LOI_NGAU_NHIEN_CA   số ca mỗi hàm (mặc định 300 — cả tệp dưới một phút); chạy dài theo đợt: 20000 (docs/bao-tri.md mục 3b, khoảng 1,5 phút)
  BANIN_LOI_NGAU_NHIEN_HAT  hạt giống (mặc định 20261128); ca lệch in kèm hạt + số thứ tự để chạy lại
Module tìm như tests/test_loi_rust.py (BANIN_LOI_RUST_TEP, rồi thư mục dựng của cargo)."""

import json
import os
import random
import sys
import unicodedata
from pathlib import Path

import pytest

CA = Path(__file__).resolve().parents[1] / 'rust' / 'crates' / 'loi' / 'ca'
pytestmark = pytest.mark.skipif(not CA.is_dir(), reason='bản đóng gói không có rust/')
if CA.is_dir():
    sys.path.insert(0, str(CA))
    import ca as C
    import sinh_ca as S

import loi_rust  # noqa: E402
from test_loi_rust import _tep  # noqa: E402

SO_CA = int(os.environ.get('BANIN_LOI_NGAU_NHIEN_CA') or 300)
HAT = os.environ.get('BANIN_LOI_NGAU_NHIEN_HAT') or '20261128'

# ---------------------------------------------------------------- ký tự
VIET = 'aàáảãạăằắẳẵặâầấẩẫậbcdđeèéẻẽẹêềếểễệghiìíỉĩịklmnoòóỏõọôồốổỗộơờớởỡợpqrstuùúủũụưừứửữựvxyỳýỷỹỵ'
VIET += VIET.upper()
DAU = '\u0300\u0301\u0303\u0309\u0323\u0302\u0306\u031b\u0340\u0341\u0344\u0345\u0331\u1dc4\u20dd'
TRANG = ' \t\n\r\x0b\x0c\x1c\x1d\x1e\x1f\x85\xa0\u1680\u180e\u2000\u2002\u2003\u2007\u2009\u200a\u200b\u2028\u2029\u202f\u205f\u3000\ufeff'
SO = '0123456789٠١٢٣٤٥٦٧٨٩۴०४০৭๑０９²³¹①⑩𝟘𝟙𝟡⁰₅Ⅻ½'
DIEU_KHIEN = ''.join(map(chr, [*range(0, 32), 0x7f, *range(0x80, 0xa0), 0xad, 0x200d, 0x200e, 0x202e, 0xfffe, 0xffff, 0xfffd]))
LA = 'ßẞİıſKÅǅǈﬁﬃŉΐΣςσẛᾼÐðƉɖĐđÞŊȷ𝐀Ａｚ㎡ℓ№™'
DAU_CAU = ' .,:;-–—_/\\|()[]+*?#%&\'"<>=~^`@!$'
TCVN3 = ''.join(map(chr, range(0x80, 0x100)))
# Unicode 16+ của Rust đổi chữ hoa / loại của vài ký tự đã có ở 15.1 (Python 3.13) — như tests/test_loi_rust.py::test_tung_ma_ky_tu
MOI_UNICODE = {0x19b, 0x264, 0x277, 0x27c, 0xa7d3, 0xa7d5, 0xab4b, 0xab4c, 0x1171e}
BAT_KY = [VIET, VIET, 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ', '0123456789', DAU, TRANG, SO, DIEU_KHIEN, LA, DAU_CAU, TCVN3]


def ky_tu(rd):
    k = rd.random()
    if k < .08:                                     # mã bất kỳ đã gán trong bảng Unicode của Python này
        while True:
            i = rd.randrange(0x30000) if rd.random() < .9 else rd.randrange(0x110000)
            if unicodedata.category(chr(i)) not in ('Cn', 'Cs', 'Co') and i not in MOI_UNICODE:
                return chr(i)
    if k < .081:
        return '\udc80'                             # surrogate lẻ: bản Rust nhường
    return rd.choice(rd.choice(BAT_KY))


def do_dai(rd):
    k = rd.random()
    return 0 if k < .05 else rd.randint(1, 4) if k < .35 else rd.randint(5, 24) if k < .8 else rd.randint(25, 120) if k < .97 \
        else rd.randint(300, 3000)


# ---------------------------------------------------------------- chuỗi có cấu trúc
HO = ['Nguyễn', 'Trần', 'Lê', 'Phạm', 'Hoàng', 'Đặng', 'Đỗ', 'Ngô', 'Vũ', 'Bùi', 'Quách', 'Ông', 'Ba']
DEM = ['Văn', 'Thị', 'Hữu', 'Đức', 'Thuỳ', 'Thùy', 'Ngọc', '']
TEN = ['A', 'An', 'Bích', 'Hòa', 'Hoà', 'Khoẻ', 'Khỏe', 'Thuý', 'Thúy', 'Oà', 'Ư', 'Sỉnh', 'Uyên', 'Quỳnh', 'Giả']
GOI = ['', '', 'Ông ', 'ông: ', 'Bà ', 'bà. ', 'Hộ ông ', 'Hộ gia đình: ', 'Họ và tên: ', 'Chủ: ']
TIEN_TO = ['CV', 'cv', 'C V', 'CH', 'ch', 'CH.', 'Y', 'Đ', 'đ', 'D', 'AA', 'BA', 'BV', 'Q', 'H', 'A', 'Ａ', 'СV', 'ĐĐ', 'QSDĐ', 'GCN', '']
NOI = ['', '', ' ', '  ', '.', ':', ': ', '-', '_', '\xa0', '/', ' . ', '\t']
DUOI = ['', '', '', ' QSDĐ', '/QĐ-UBND', ' (2)', '.', '..', 'a', 'B', ' / 4654 / QĐ-UBND', 'q s', ' ', '\n']
THON = ['Triệu', 'Bưởi', 'An Đức', 'Hố Trúc', 'Vũ Xá', 'Vũ Trù Trại', 'Hoàng Lạt', 'Mỹ Sơn', 'Trại Giữa', 'Trung', 'Dục Quang', 'Giếng',
        'Trung Tâm', 'Liên Phong', 'Khả Lý', '12', '5']
CAP_THON = ['Thôn', 'thôn', 'THÔN', 'TDP', 'tdp', 'Tổ dân phố', 'TỔ DÂN PHỐ', 'Tổ', 'Xóm', 'Khu', 'Khu phố', 'làng.', '']
XA = ['Đan Hội', 'Cẩm Lý', 'Vũ Xá', 'Bích Động', 'Nếnh', 'Khám Lạng', 'Tự Lạn', 'Quảng Minh', 'Đại Hội', 'Việt Yên']
CAP_XA = ['xã', 'Xã', 'XÃ', 'phường', 'Phường', 'P.', 'p.', 'thị trấn', 'TT.', 'tt', '']
CAP_HUYEN = ['', '', ', huyện Lục Nam', ', Việt Yên', ', huyện Việt Yên', ', thị xã Việt Yên', ' - Lục Nam']
CAP_TINH = ['', '', ', tỉnh Bắc Giang', ', Bắc Giang', ', Tp Bắc Ninh', ', Tỉnh Bắc Ninh', ', Thành phố Bắc Ninh', '.']
NHAN_DC = ['', '', 'Địa chỉ: ', 'Địa chỉ thửa đất: ', 'thường trú: ', 'Nơi thường trú: ', 'Tại: ']


def _so(rd, n):
    """n chữ số, đôi khi chữ số Unicode lẫn vào."""
    nhom = rd.choice(['0123456789'] * 6 + ['٠١٢٣٤٥٦٧٨٩', '０１２３４５６７８９', '𝟘𝟙𝟚𝟛𝟜𝟝𝟞𝟟𝟠𝟡'])
    return ''.join(rd.choice(nhom) if rd.random() < .97 else rd.choice(SO) for _ in range(n))


def _ngay(rd):
    d, t, n = rd.randint(0, 35), rd.randint(0, 14), rd.choice([rd.randint(1790, 2110), rd.randint(0, 99), rd.randint(0, 9999)])
    k = rd.random()
    if k < .55:
        noi = rd.choice(['/', '/', '.', '-', ' ', ' / ', ''])
        return f'{d:0{rd.choice([1, 2])}d}{noi}{t:0{rd.choice([1, 2])}d}{noi}{n}'
    if k < .75:
        return f'{n:04d}-{t:02d}-{d:02d}' + rd.choice(['', ' 00:00:00', 'T10:20', ' ', 'T'])
    cau = f'ngày {d} tháng {t} năm {n}'
    return rd.choice([cau, cau.upper(), cau.title(), unicodedata.normalize('NFD', cau), 'Ngày .. ' + cau[5:]])


def _ten(rd):
    t = ' '.join(x for x in (rd.choice(HO), rd.choice(DEM), rd.choice(DEM) if rd.random() < .3 else '', rd.choice(TEN)) if x)
    t = rd.choice(GOI) + rd.choice([t, t, t.upper(), t.lower()])
    if rd.random() < .15:
        t += rd.choice([' + ', ' và ', ', ', ' - ']) + _ten(rd)
    return t


def _dia_chi(rd):
    p = [f'{rd.choice(CAP_THON)} {rd.choice(THON)}'.strip()] if rd.random() < .8 else []
    if rd.random() < .25:
        p.insert(0, f'Xóm {rd.choice(THON)}')
    if rd.random() < .8:
        p.append(f'{rd.choice(CAP_XA)} {rd.choice(XA)}'.strip())
    if rd.random() < .15:
        p.append(f'(Nay là {rd.choice(CAP_XA)} {rd.choice(XA)})')
    s = rd.choice(NHAN_DC) + rd.choice([', ', ',', ' - ', ' – ', '; ']).join(p) + rd.choice(CAP_HUYEN) + rd.choice(CAP_TINH)
    return rd.choice([s, s, s.upper(), s.lower()])


def _to(rd):
    k = rd.random()
    if k < .4:
        return _so(rd, rd.choice([1, 1, 2, 2, 3, 3, 4, 5, 19, 20]))
    if k < .55:
        return _so(rd, rd.randint(1, 3)) + rd.choice(['.0', '.00', '.5', 'a', 'A', '²', '_12', '_', '-', ' ', '\xa0', ',0'])
    if k < .7:
        return rd.choice(['', '-', '+', ' ', '0', '00', '-0', '.0', '-.0', '--7', '—', '_'])
    n = rd.randint(1, 5)
    return rd.choice([',', ', ', ';', '; ', ',,']).join(
        _so(rd, rd.randint(1, 3)) + (rd.choice(['-', '–', ' - ', '-']) + _so(rd, rd.randint(1, 3)) if rd.random() < .3 else '') for _ in range(n))


def _dien_tich(rd):
    k = rd.random()
    if k < .5:
        nguyen = _so(rd, rd.randint(1, 7))
        if len(nguyen) > 3 and rd.random() < .5:
            nhom = rd.choice(['.', ',', ' ', '\xa0', '_'])
            nguyen = nhom.join(nguyen[max(0, i - 3):i] for i in range(len(nguyen), 0, -3)[::-1])
        return rd.choice(['', '+', '-', ' ']) + nguyen + (rd.choice(['.', ',']) + _so(rd, rd.randint(0, 6)) if rd.random() < .6 else '') + \
            rd.choice(['', '', ' m²', 'm2', ' m', 'e5', 'e', 'E-3', ' '])
    return rd.choice(['inf', '-Infinity', 'nan', 'NaN', '1e999', '0x10', '1_000', '1__0', '_1', '1e+5', '.', '+.5', ',5', '12,', '1,2,3'])


def _ma(rd):
    k = rd.random()
    if k < .45:
        return rd.choice(TIEN_TO) + rd.choice(NOI) + _so(rd, rd.choice([5, 6, 6, 6, 7, 8, 1, 3, 12])) + rd.choice(DUOI)
    if k < .75:
        to, thua = _so(rd, rd.randint(1, 3)), _so(rd, rd.randint(1, 4))
        ma = f'CHUACOGIAY_{_so(rd, rd.choice([5, 5, 4]))}_{to}{rd.choice(["", "", "a"])}_{thua}{rd.choice(["", "", "B"])}'
        return rd.choice(['', ' ', 'DDK_']) + rd.choice([ma, ma, ma.lower()]) + rd.choice(['', '', ' (2)', '\n', '  '])
    if k < .9:
        n = rd.choice([9, 12, 12, 11, 13])
        s = _so(rd, n)
        return ' '.join(s[i:i + 4] for i in range(0, n, 4)) if rd.random() < .3 else s
    return rd.choice(['DDK_CHUA_RO_', 'COM1', 'con', 'LPT9.a', '.', '..', 'a/b', 'a\\b', 'C:\\x', '_ab1', 'a*b?c']) + _so(rd, rd.randint(0, 3))


CAU_TRUC = [_ngay, _ten, _dia_chi, _to, _dien_tich, _ma]


# ---------------------------------------------------------------- làm hỏng chuỗi
def bien_doi(s, rd):
    for _ in range(rd.choice([1, 1, 2, 3, 5])):
        n = len(s)
        i = rd.randrange(n + 1)
        j = min(n, i + rd.choice([1, 2, 5, 20, 80]))
        k = rd.randrange(12)
        if k == 0:
            s = s[:i] + s[j:]
        elif k in (1, 2):
            s = s[:i] + ''.join(ky_tu(rd) for _ in range(rd.choice([1, 1, 3]))) + s[i:]
        elif k == 3:
            s = s[:i] + s[i:j].swapcase() + s[j:]
        elif k == 4:
            s = rd.choice([str.upper, str.lower, str.title, str.casefold, str.capitalize])(s)
        elif k == 5:
            s = s[:i] + unicodedata.normalize(rd.choice(['NFD', 'NFC', 'NFKD', 'NFKC']), s[i:j]) + s[j:]
        elif k == 6:
            s = s.replace(' ', rd.choice(TRANG), rd.choice([1, -1]))
        elif k == 7:
            s = s[:i] + rd.choice(DAU) + s[i:]
        elif k == 8:
            s = s.translate({ord('0') + d: ord(rd.choice(['٠', '０', '𝟘'])) + d for d in range(10)})
        elif k == 9:
            s = s[:i] + s[i:j] * rd.choice([2, 3, 30]) + s[j:]
        elif k == 10:
            s = s[:i] + rd.choice(DAU_CAU) + s[i:]
        else:
            s = rd.choice(['', ' ', '  ', '\xa0', '\t', '\u3000']) + s + rd.choice(['', ' ', '\n', '\xa0', '.', ':'])
    return s


def chu(rd):
    """Một chuỗi đầu vào: chuỗi miền / ca chuẩn làm hỏng, chuỗi có cấu trúc, hay ký tự bất kỳ."""
    k = rd.random()
    if k < .35:
        s = bien_doi(rd.choice(S.MOI), rd)
    elif k < .7:
        s = rd.choice(CAU_TRUC)(rd)
        s = bien_doi(s, rd) if rd.random() < .5 else s
    else:
        s = ''.join(ky_tu(rd) for _ in range(do_dai(rd)))
    k = rd.random()
    return unicodedata.normalize('NFD', s) if k < .12 else unicodedata.normalize('NFC', s) if k < .2 else s


def gia_tri(rd):
    """Như chu(), đôi khi None / số (hàm nhận ô Excel)."""
    k = rd.random()
    if k < .9:
        return chu(rd)
    return rd.choice([None, 0, 7, 1965, -3, 47.0, 0.5, 1e16, 1e-5, -0.0, float('inf'), float('nan'), True, 2**63, 12.5, 1974.0])


def to_ngau(rd):
    return _to(rd) if rd.random() < .7 else gia_tri(rd)


def dc_ngau(rd):
    return _dia_chi(rd) if rd.random() < .5 else bien_doi(_dia_chi(rd), rd) if rd.random() < .6 else gia_tri(rd)


def dv_ngau(rd):
    """Đơn vị (thôn) đang chọn — bản Python đọc từ biến môi trường, nên không có ký tự NUL (os.environ không nhận)."""
    return rd.choice([None, '', 'An Đức', 'AN ĐỨC', 'vũ trù', 'Lạ', 'Hố Trúc', chu(rd).replace('\x00', '')])


# ---------------------------------------------------------------- hàm và đầu vào (cùng dạng tham số với ca, ca.py / sinh_ca.py)
SINH = {ten: (lambda rd, chi=ten in S.CHI_CHUOI: [chu(rd) if chi else gia_tri(rd)]) for ten in S.MOT_CHU}
for _h in ('kd', 'sach', 'gon_dien_thoai', 'loai_dien_thoai', 'co_ten', 'chu_gon', 'ten_xa_cu', 'ngay_cho_lich', 'chuoi_dien_tich',
             'o_ngay_D', 'vi_tri_gioi_tinh', 'ngay_o', 'cg_chu_hien', 'gon_ocr', 'dien_tich_don'):
    SINH[_h] = lambda rd: [gia_tri(rd)]
for _h in ('names_close', 'ten_cut', 'kieu_lech', 'digits_close'):
    SINH[_h] = lambda rd: [gia_tri(rd), gia_tri(rd)] if rd.random() < .5 else (lambda a: [a, bien_doi(a, rd)])(chu(rd))
SINH.update({
    'doc_ngay': lambda rd: [gia_tri(rd), rd.random() < .5],
    'tcvn3_sang_unicode': lambda rd: [gia_tri(rd), rd.choice([None, 'tcvn3', 'unicode'])],
    'phan_loai_nhan': lambda rd: [chu(rd), {'ONT', 'CLN', 'LUC'}],
    'tach_dong': lambda rd: [[gia_tri(rd) for _ in range(rd.randint(0, 4))]],
    'make_key': lambda rd: [to_ngau(rd), to_ngau(rd)],
    'khoa_to_thua': lambda rd: [to_ngau(rd), to_ngau(rd)],
    'c_tu_to_thua': lambda rd: [rd.choice(['07519', '', ' 07519 ', _so(rd, 5)]), to_ngau(rd), to_ngau(rd)],
    'c_dong': lambda rd: [rd.choice(['07519', '']), to_ngau(rd), to_ngau(rd), to_ngau(rd), to_ngau(rd)],
    'chuoi_day_to': lambda rd: [[_to(rd) for _ in range(rd.randint(0, 6))]],
    'xa_ngoai': lambda rd: [dc_ngau(rd), S.QUY_DOI_CAM_LY],
    'chon_xa_cu': lambda rd: [dc_ngau(rd), S.QUY_DOI_CAM_LY, dv_ngau(rd)],
    'to_thua_bddc': lambda rd: [to_ngau(rd), to_ngau(rd), dc_ngau(rd), rd.choice([S.QUY_DOI_CAM_LY, S.QUY_DOI_VIET_YEN, None, {}]), dv_ngau(rd)],
    'hai_cap': lambda rd: [dc_ngau(rd), rd.choice([None, S.HAI_CAP_CAM_LY]), ['An Đức', 'Hố Trúc', 'Vũ Trù Trại', 'Trung Tâm'],
                           {'my son': ['Liên Phong'], 'trai giua': ['Trung Tâm', 'Liên Phong']}],
    'dien_tich_tu_o': lambda rd: [rd.choice([_dien_tich(rd), gia_tri(rd)]), rd.choice([None, 95.0, '3,8 m', '1965', ''])],
    'ngay_sinh_tu_o': lambda rd: [rd.choice([_ngay(rd), gia_tri(rd)]), rd.choice([None, 95.0, '1965', '02/11/1974', ''])],
    'gia_tri_widget': lambda rd: [rd.choice(['D', 'J', 'AA', 'H', 'Z']), gia_tri(rd)],
})


# ---------------------------------------------------------------- so
def _dang(v):
    """Kết quả để so: JSON của ca.ma_hoa (phân biệt kiểu, set đã sắp); kiểu ca không lưu thì repr."""
    try:
        return json.dumps(C.ma_hoa(v), ensure_ascii=False)
    except C.KhongLuu:
        return repr(v)


def ket(f, vao, m, rust):
    """('ok', kết quả) | ('loi', câu ValueError, ô) | ('nhuong', …) — chỉ bản Rust | ('hong', …) — Rust hoảng | ('khac', loại lỗi)."""
    try:
        return 'ok', _dang(f(*vao))
    except (TypeError, UnicodeEncodeError, m.KhongChac) as e:
        return 'nhuong' if rust else 'khac', type(e).__name__
    except ValueError as e:
        return 'loi', str(e), getattr(e, 'truong', None)
    except m.PanicException as e:
        return 'hong', str(e)[:200]
    except (Exception, SystemExit) as e:  # noqa: BLE001 — bản Python ném lỗi khác: so loại lỗi
        return 'khac', type(e).__name__


def chep(vao):
    """Bản sao sâu (hàm được phép sửa tham số)."""
    return C.giai_ma(C.ma_hoa(vao))


def mot(ten, vao, py, rs, m):
    """(kết quả Python, kết quả Rust, có lệch không)."""
    p = ket(py, chep(vao), m, False)
    r = ket(rs, chep(vao), m, True)
    return p, r, r[0] != 'nhuong' and r != p


def thu_gon(ten, vao, py, rs, m):
    """Bỏ dần từng khúc ký tự của mỗi tham số chuỗi khi ca vẫn lệch."""
    vao, luot = list(vao), 0
    for i in range(len(vao)):
        n = len(vao[i]) // 2 if isinstance(vao[i], str) else 0
        while n and luot < 3000:
            j, doi = 0, False
            while j < len(vao[i]) and luot < 3000:
                thu = vao[:i] + [vao[i][:j] + vao[i][j + n:]] + vao[i + 1:]
                luot += 1
                if mot(ten, thu, py, rs, m)[2]:
                    vao, doi = thu, True
                else:
                    j += n
            n = n if doi and n == 1 else n // 2
    return vao


@pytest.fixture(scope='module')
def m():
    tep = _tep()
    mod = loi_rust.load(tep) if tep else None
    if mod is None:
        pytest.skip('chưa dựng module banin_loi (cargo build --release -p banin_loi_py trong rust/)')
    return mod


@pytest.fixture(scope='module')
def rust(m):
    C._nap_duong()
    return C.ham_rust(m)


@pytest.mark.parametrize('ten', sorted(SINH))
def test_ngau_nhien_trung_ban_python(ten, m, rust):
    py = lambda *a: C.goi_goc(ten, list(a))  # noqa: E731
    rs = rust[ten]
    rd = random.Random(f'{HAT}:{ten}')
    dem, lech = {'ok': 0, 'loi': 0, 'khac': 0, 'nhuong': 0}, []
    for k in range(SO_CA):
        vao = SINH[ten](rd)
        p, r, sai = mot(ten, vao, py, rs, m)
        if sai:
            gon = thu_gon(ten, vao, py, rs, m)
            lech.append((k, gon, *mot(ten, gon, py, rs, m)[:2]))
            if len(lech) >= 5:
                break
        else:
            dem['nhuong' if r[0] == 'nhuong' else p[0]] += 1
    print(f'{ten}: {SO_CA} ca, {dem}')
    assert not lech, f'{ten} lệch bản Python (hạt {HAT}, {len(lech)} ca, đã thu gọn): ' + '; '.join(
        f'#{k} vào={vao!r} python={p!r} rust={r!r}' for k, vao, p, r in lech)
    # đầu vào phải thật sự so được: bản Rust nhường quá nửa thì bộ sinh không còn thử bản Rust
    assert dem['nhuong'] * 2 <= SO_CA, (ten, dem)
