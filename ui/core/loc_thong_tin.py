# -*- coding: utf-8 -*-
"""Lọc văn bản OCR của một trang (GCN / thẻ) thành danh sách "thông tin đưa được vào Excel" cho bảng Văn bản của khung ảnh
trang Rà soát OCR (19/11/2026, chuyển từ bản mở rộng Streamlit — người dùng 10/11/2026: "phần văn bản này, chỉ hiện những thông tin
có thể lấy vào Excel, mỗi cái 1 dòng, ấn vào 1 lần là copy được").

Tuyến trang ảnh (ui/api/routers/ra_soat_ocr_anh.py, trung_tam/routers/ra_soat_anh.py) gắn `loc` cho từng trang; khung ảnh
(ui/web/src/components/chung/ImageViewer.vue) vẽ bảng Văn bản từ đó — bấm một dòng là chép.

loc(text, focus, kind) -> danh sách mục, theo thứ tự trên trang:
    ['o', cột, nhãn, giá trị, sao]   một thông tin (cột Excel 'H', 'I'… hoặc ''); sao = 1: lấy từ phần "đọc lại dòng viết tay",
                                     sao = 2: lấy từ một câu biến động (trang "Những thay đổi sau khi cấp")
    ['b', [[nhãn ô, giá trị], …]]    một dòng bảng (GCN nhiều thửa): mỗi ô bấm chép riêng
    ['k', nhãn, giá trị]             dòng còn lại không nhận ra nhãn (không phải câu in sẵn) — vẫn hiện để không mất thông tin
Không ném lỗi ra ngoài: gặp văn bản lạ thì trả những gì đã lọc được.
"""
import re
import unicodedata

from core import paths  # noqa: F401  (đưa scripts/ vào sys.path)
import loi_rust

PHIEN_BAN = 1


def kd(s):
    """Bỏ dấu + IN HOA, GIỮ NGUYÊN ĐỘ DÀI (mỗi ký tự ra đúng một ký tự): vị trí khớp trên chuỗi này dùng được cho chuỗi gốc."""
    out = []
    for ch in s:
        if ch in 'Đđ':
            out.append('D')
            continue
        c = unicodedata.normalize('NFD', ch)[0]
        if unicodedata.category(c) == 'Mn':
            out.append('*')
            continue
        u = c.upper()
        out.append(u if len(u) == 1 else c)
    return ''.join(out)


def _so(s):
    """Số diện tích trong s -> dạng nhập được vào ô (chấm thập phân, không dấu nghìn): '3573,2' -> '3573.2',
    '1.410' -> '1410', '5,974.3' -> '5974.3'. Không có số -> None."""
    m = re.search(r'\d[\d.,]*', s or '')
    if not m:
        return None
    t = m.group(0).rstrip('.,')
    n = t.count('.') + t.count(',')
    if '.' in t and ',' in t:
        i = max(t.rfind('.'), t.rfind(','))
        t = re.sub(r'[.,]', '', t[:i]) + '.' + t[i + 1:]
    elif n == 1:
        i = max(t.find('.'), t.find(','))
        if len(t) - i - 1 == 3 and i <= 3 and t[0] != '0':      # 1.410 = một nghìn bốn trăm mười
            t = t[:i] + t[i + 1:]
        else:
            t = t[:i] + '.' + t[i + 1:]
    elif n > 1:
        t = re.sub(r'[.,]', '', t)
    return t


_KDD = re.compile(r'\[\s*không đọc được\s*\]', re.I)
_VIEN = ' \t|:;,.-–—…'


def _gon(s):
    return re.sub(r'\s+', ' ', _KDD.sub(' ', s or '')).strip(_VIEN).strip()


# ------------------------------------------------------------------ câu in sẵn, tiêu đề, chữ ký: bỏ
_BO = re.compile('|'.join([
    r'^CONG HOA XA HOI CHU NGHIA', r'^VIET NAM$', r'^DOC LAP.{0,4}TU DO.{0,4}HANH PHUC', r'SOCIALIST REPUBLIC', r'^INDEPENDENCE',
    r'^GIAY CHUNG NHAN$', r'^QUYEN SU DUNG DAT', r'^QUYEN SO HUU', r'^CHUNG NHAN$', r'^HUYEN LUC NAM(\s*-\s*TINH BAC GIANG)?$', r'^TINH BAC GIANG$',
    r'NGUOI DUOC CAP GIAY CHUNG NHAN', r'^SUNG BAT KY NOI DUNG', r'^HONG GIAY CHUNG NHAN', r'KHAI BAO NGAY VOI CO QUAN CAP',
    r'^GIAY CHUNG NHAN; KHI BI MAT', r'SCANNED WITH', r'CAMSCANNER', r'DUOC QUET BANG',
    r'XAC NHAN CUA CO QUAN', r'^CO THAM QUYEN$', r'^NOI DUNG THAY DOI VA CO SO PHAP LY', r'^NGAY,? ?THANG,? ?NAM \|',
    r'^BANG LIET KE TOA DO', r'^TOA DO DINH THUA', r'^DINH \| X \| Y', r'^\d+ \| \d{6,}[.,]\d+ \| \d{5,}[.,]\d+',
    r'THONG TIN CHI TIET DUOC THE HIEN', r'^CAN CUOC( CONG DAN)?$', r'IDENTITY CARD', r'^CUC TRUONG', r'^QUAN LY HANH CHINH',
    r'DIRECTOR GENERAL', r'FOR ADMINISTRATIVE', r'NGON TRO', r'INDEX FINGER', r'^DATE OF EXPIRY', r'^BO CONG AN', r'<<',
    r'^GIAY CHUNG MINH NHAN DAN', r'^KHONG THOI HAN$', r'^VAO SO CAP GIAY CHUNG NHAN$', r'^\(?KY,? ?(GHI RO HO TEN|DONG DAU)',
    r'^MA VACH', r'^\(?BANG CHU\b', r'^[A-Z ]{0,45}MET VUONG\)?\W*$', r'CHUYEN TIEP TRANG BO SUNG',
    r'^-?\s*(HLGT|HLAT|HLATGT|HL)\s*:', r'^SDC\b', r'THEO THU TU DOC|TRANG TRAI ROI TRANG PHAI', r'CHUA DUOC DO DAC CHINH XAC', r'THUOC HANH LANG', r'^[A-Z ]{2,20},\s*NGAY\W*THANG\b', r'^DUOC QUYEN SU DUNG\W*$', r'^CHUNG THUC$', r'^BAN SAO DUNG VOI BAN CHINH', r'^QUYET DINH SO\b', r'^QD SO\b', r'^(QUAN )?CO THAM QUYEN$', r'^XAC NHAN CUA CO$',
]))
# chữ ghi trên sơ đồ thửa đất (đường, mương…) — dòng ngắn không có dấu hai chấm
_SODO = re.compile(r'^(TIM )?DUONG\b|^MUONG\b|^CHI GIOI\b|^GIAO THONG$|^HANH LANG\b|^NGO\b|^KENH\b|^RANH\b|^AO\b|^BO\b|^SONG\b|^SUOI\b|'
                   r'^QL\W|^TL\W|^DT\W|^[A-Z]{3}(\+[A-Z]{3})*$|^[A-Z]{3}(\+[A-Z]{3})*\s+\d')
# tiêu đề phần -> đổi "phần đang đọc" (dòng tiêu đề không hiện)
_PHAN = [
    ('het', re.compile(r'CAN CHU Y')),                                    # lời dặn cuối trang: bỏ tới hết trang
    ('bd', re.compile(r'NHUNG THAY DOI SAU KHI CAP|NOI DUNG THAY DOI VA CO SO PHAP LY|^TRANG BO SUNG')),
    ('nguoi', re.compile(r'NGUOI SU DUNG DAT, CHU SO HUU|TEN NGUOI SU DUNG DAT|^CONG HOA XA HOI|^GIAY CHUNG NHAN$|^CHUNG NHAN$')),
    ('thua', re.compile(r'THUA DAT, NHA O VA TAI SAN|THONG TIN THUA DAT|THUA DAT DUOC QUYEN SU DUNG|'
                        r'^(\d+|[IVX]+)\s*[.-]\s*THUA DAT\s*:?$|^THEO BANG LIET KE')),
    ('sodo', re.compile(r'SO DO THUA DAT')),
]
_TIEU_DE = re.compile(r'^(I|II|III|IV|V|VI|VII)\s*[-.]\s*\S|^\d\s*[.-]\s*(THONG TIN|SO DO|NHUNG THAY DOI|NGUOI SU DUNG)')
_KY = re.compile(r'^(TM|KT|K/T|K\.T|TUQ|TL)?[.\s]*(UY BAN NHAN DAN|UBND|CHU TICH|PHO CHU TICH|GIAM DOC|PHO GIAM DOC|'
                 r'CHI NHANH( VAN PHONG)?|VAN PHONG( DANG KY)?|DANG KY DAT DAI|SO TAI NGUYEN|PHONG TAI NGUYEN)\b')
_SERI = re.compile(r'^(?:SO\s*)?([A-Z]{1,2})\s?(\d{6,8})\s*\.?$')
_NGAY_TD = re.compile(r'^\d{1,2}\s*[./-]\s*\d{1,2}\s*[./-]\s*\d{2,4}$')

# ------------------------------------------------------------------ nhãn (tìm trên chuỗi bỏ dấu IN HOA)
_B = r'(?<![A-Z0-9])'
_S = r'\s*[:|]*\s*(?:\|\s*)?'          # sau nhãn: dấu hai chấm / gạch bảng tùy có
_S1 = r'\s*[:|]+\s*(?:\|\s*)?'         # … bắt buộc có
_NHAN = [
    # người
    ('ten', _B + r'(?:HO\s+)?(?:ONG|BA)(?:\s*\(\s*BA\s*\))?' + _S1),
    ('ten2', _B + r'(?:HO\s+)?(?:ONG|BA)\s+(?=\S)'),
    ('ten', r'HO,? CHU DEM VA TEN KHAI SINH\s*/\s*FULL NAME\s*:?\s*|HO VA TEN(?:\s*/\s*FULL NAME)?\s*:?\s*|' + _B + r'HO TEN\s*:\s*'),
    ('sinh', _B + r'(?:NGAY, THANG, NAM SINH|NGAY SINH|SINH NGAY|NAM SINH|SINH NAM)(?:\s*/\s*DATE OF BIRTH)?' + _S),
    ('id', r'SO DINH DANH CA NHAN\s*/\s*PERSONAL IDENTIFICATION NUMBER\s*:?\s*|SO\s*/\s*NO\b\.?\s*:?\s*'),
    ('id', _B + r'(?:SO\s+)?(?:CAN CUOC CONG DAN|CAN CUOC|CCCD|CMTND|CMND|CHUNG MINH NHAN DAN)(?:\s+SO)?' + _S),
    ('gioi', _B + r'GIOI TINH(?:\s*/\s*SEX)?\s*:?\s*'),
    ('dc_tt', _B + r'(?:DIA CHI THUONG TRU|DI CHI THUONG TRU|HO KHAU THUONG TRU|NOI DKHK THUONG TRU|NOI THUONG TRU|NOI CU TRU|'
                   r'THUONG TRU TAI|DIA CHI TAI|TRU TAI)(?:\s*/\s*PLACE OF RESIDENCE)?' + _S),
    ('dc_thua', _B + r'DIA CHI THUA DAT' + _S),
    ('dc', _B + r'DIA CHI' + _S1),
    # thửa
    ('thua', _B + r'(?:THUA DAT SO|THUA SO|SO THUA)' + _S),
    ('to', _B + r'(?:TO BAN DO SO|SO TO BAN DO)' + _S),
    ('dt_tong', _B + r'TONG DIEN TICH\s*:?\s*'),
    ('dt', _B + r'DIEN TICH' + _S1),
    ('qsd', r'DUOC QUYEN SU DUNG[\s.(]*(?=\d)'),
    ('md', _B + r'(?:MUC DICH SU DUNG(?: DAT)?|LOAI DAT)' + _S1),
    ('th', _B + r'THOI HAN SU DUNG(?: DAT)?' + _S1),
    ('ng', _B + r'NGUON GOC SU DUNG(?: DAT)?' + _S1),
    ('gc', _B + r'GHI CHU\s*:?\s*'),
    # cấp giấy
    ('vs', _B + r'(?:SO VAO SO(?: CAP)?(?: GIAY CHUNG NHAN(?: QUYEN SU DUNG DAT)?| GCN| GIAY)?|'
                r'VAO SO CAP GIAY CHUNG NHAN(?: QUYEN SU DUNG DAT)?\s*\.*\s*SO)\s*[:.]*\s*'),
    ('ph', _B + r'SO PHAT HANH(?: GCN)?\s*:?\s*'),
    ('ngay', _B + r'NGAY\s*\.*\s*\d{1,2}\s*\.*\s*THANG\s*\.*\s*\d{1,2}\s*\.*\s*NAM\s*\.*\s*\d{4}'),
    # có trên giấy nhưng không có cột trong Excel: bỏ (kèm giá trị)
    ('bo1', r'QUOC TICH(?:\s*/\s*NATIONALITY)?\s*:?\s*|QUE QUAN(?:\s*/\s*PLACE OF ORIGIN)?\s*:?\s*|'
            r'DAC DIEM NHAN DANG(?:\s*/\s*PERSONAL IDENTIFICATION)?\s*:?\s*|NOI DANG KY KHAI SINH(?:\s*/\s*PLACE OF BIRTH)?\s*:?\s*|'
            r'NGAY, THANG, NAM CAP(?:\s*/\s*DATE OF ISSUE)?\s*:?\s*|NGAY, THANG, NAM HET HAN(?:\s*/\s*DATE OF EXPIRY)?\s*:?\s*|'
            r'NGUYEN QUAN\s*:?\s*'),
    ('bo', r'^\W*(?:(?:\d+|[A-ZD])\s*[.)])?\s*(?:NHA O|CONG TRINH XAY DUNG KHAC|RUNG SAN XUAT LA RUNG TRONG|CAY LAU NAM)\s*:\s*'),
    ('bo', r'CO GIA TRI DEN\s*:?\s*|NGAY, THANG, NAM\s*/\s*DATE, MONTH, YEAR\s*:?\s*|DAN TOC\s*:\s*|TON GIAO\s*:\s*|'
           + _B + r'CAP NGAY' + _S + '|' + _B + r'TAI\s*[:|]\s*(?:\|\s*)?|BANG CHU\s*:\s*|QUYET DINH SO\s*:?\s*|' + _B + r'QD SO\s*:?\s*|'
           r'HINH THUC SU DUNG' + _S + r'|(?:^|[+\-–])\s*SU DUNG (?:RIENG|CHUNG)\s*:\s*|TONG SO THUA\s*:?\s*|'
           r'DIEN TICH XAY DUNG\s*:?\s*|DIEN TICH SAN\s*:?\s*|DIEN TICH CO RUNG\s*:?\s*|KET CAU(?: CHU YEU)?\s*:\s*|'
           r'CAP \(\s*HANG\s*\)\s*:?\s*|CAP CONG TRINH\s*:?\s*|HINH THUC SO HUU\s*:?\s*|SO TANG\s*:\s*|NAM HOAN THANH XAY DUNG\s*:?\s*|THOI HAN SO HUU\s*:?\s*|'
           r'TEN CONG TRINH\s*:?\s*|HANG MUC CONG TRINH\s*:?\s*|NGUON GOC TAO LAP\s*:?\s*|'
           r'THONG TIN TAI SAN GAN LIEN VOI DAT\s*:?\s*|TAI SAN GAN LIEN VOI DAT\s*:?\s*'),
]
_NHAN = [(i, re.compile(r)) for i, r in _NHAN]
_NHIEU_DONG = {'dc_tt': 2, 'dc_thua': 2, 'dc': 2, 'tai': 2, 'md': 2, 'th': 2, 'ng': 3, 'gc': 3}
_DIA_CHI = ('dc_tt', 'dc', 'dc_thua', 'tai')
_DON_VI = re.compile(r'^(HUYEN|TINH|THANH PHO|THI XA|THI TRAN|XA|PHUONG)\b')
_DAU_DC = re.compile(r'^(THON|XOM|XA|KHU|TO|BAN|LANG|PHO|AP|DOI|SO NHA|THI TRAN|PHUONG)\b')
_KHONG_TEN = {'cccd', 'cmnd', 'cmtnd', 'số', 'địa', 'căn'}       # so chữ CÓ DẤU (viết thường): "Số CMND", "Địa chỉ", "Căn cước"
_CAP_SINH = {('sinh', 'năm'), ('sinh', 'ngày'), ('năm', 'sinh'), ('ngày', 'sinh')}
_COT_BANG = [('T', 'Tờ', r'TO BAN DO|SO TO'), ('U', 'Thửa', r'THUA'), ('AA', 'Diện tích', r'DIEN TICH'), ('', 'Hình thức', r'HINH THUC'),
             ('Z', 'Loại đất', r'MUC DICH|LOAI DAT'), ('', 'Thời hạn', r'THOI HAN'), ('AB', 'Nguồn gốc', r'NGUON GOC'),
             ('', 'Ghi thêm', r'GHI THEM|GHI CHU')]
_BD_DAU = re.compile(r'^[\s.\-]*(THE CHAP|XOA|GIAI CHAP|DANG KY|XAC NHAN|CHUYEN|TANG CHO|(DE )?THUA KE|NHAN |NOI DUNG|DINH CHINH|'
                     r'NGUOI SU DUNG DAT|CHU SU DUNG|THAY DOI|CAP DOI|TACH|HOP THUA|THU HOI|GIA HAN|DA |DOI TEN|GOP VON)')
_BD_NGAY = re.compile(r'^(?:[A-Z .]{2,20},\s*)?NGAY\s*\.*\s*(\d{1,2})\s*\.*\s*THANG\s*\.*\s*(\d{1,2})\s*\.*\s*NAM\s*\.*\s*(\d{4})\W*$')
_BD_TC = re.compile(r'THE CHAP|GIAI CHAP|BAO LANH')
_BD_CQ = re.compile(r'CHUYEN NHUONG|TANG CHO|THUA KE|CHUYEN QUYEN|DINH CHINH|DOI TEN|THAY DOI')
_LY_DO = [('CHUYEN NHUONG', 'Chuyển nhượng'), ('TANG CHO', 'Tặng cho'), ('THUA KE', 'Thừa kế')]
_NHAN_COT = {'H': 'Họ tên', 'O': 'Người SD mới', 'J': 'Năm sinh', 'I': 'CCCD', 'AZ': 'CMND', 'P': 'CCCD người mới', 'K': 'Giới tính',
             'L': 'Thường trú', 'Q': 'Địa chỉ người mới', 'X': 'Địa chỉ thửa', 'U': 'Thửa', 'T': 'Tờ', 'AA': 'Diện tích',
             'C': 'Số phát hành', 'D': 'Ngày cấp', 'E': 'Số vào sổ', 'Z': 'Loại đất', 'AB': 'Nguồn gốc', 'R': 'Lý do'}


def _tim_nhan(K):
    """[(đầu, cuối, mã nhãn)] không chồng nhau, theo thứ tự trên dòng (trùng chỗ: nhãn bắt đầu trước, rồi dài hơn)."""
    ds = []
    for ma, rx in _NHAN:
        for m in rx.finditer(K):
            if m.end() > m.start():
                ds.append((m.start(), -(m.end() - m.start()), m.end(), ma))
    ds.sort()
    out, het = [], 0
    for a, _d, b, ma in ds:
        if a >= het:
            out.append((a, b, ma))
            het = b
    return out


def _nhan_dong(s, K):
    # nhãn trên một dòng, đã bỏ các chỗ khớp nhầm
    out, co_id = [], False
    for x in _tim_nhan(K):
        a, b, ma = x
        if ma == 'ten2' and not _ten2_ok(s, a, b):
            continue
        if ma == 'sinh':                                      # "… Văn Năm sinh năm 1960": chữ "Năm" đầu là tên, nhãn là "sinh năm"
            m2 = re.match(r'(?:NAM|NGAY)\s+SINH\s+(?:NAM|NGAY)\b\s*:?\s*', K[a:])
            if m2:
                a, b = a + K[a:].index('SINH'), a + m2.end()
                x = (a, b, ma)
        if ma == 'bo' and re.match(r'\s*(CAP NGAY|TAI)\b', K[a:b]) and not (co_id or (a == 0 and K[a:b].lstrip().startswith('TAI'))):
            continue
        co_id = co_id or ma == 'id'
        out.append(x)
        if ma == 'gc':
            break
    return out


def _ten_tu(s):
    """Họ tên ở đầu s (các chữ viết hoa liền nhau, 2–6 chữ) hoặc ''."""
    s = re.sub(r'^[\s:|]*(?:(?:ông|bà|Ông|Bà|ÔNG|BÀ)\s+)?', '', s)
    tu = [(m.start(), m.end(), m.group(2)) for m in re.finditer(r'(\s*)([^\W\d_]+)', s)]
    out, het = [], 0
    for i, (a, b, w) in enumerate(tu):
        if a != het or not w[0].isupper() or w.lower() in _KHONG_TEN:
            break
        sau = tu[i + 1][2].lower() if i + 1 < len(tu) and tu[i + 1][0] == b else ''
        sau2 = tu[i + 2][2].lower() if i + 2 < len(tu) and tu[i + 2][0] == tu[i + 1][1] else ''
        if (w.lower(), sau) in _CAP_SINH and not (w.lower() in ('năm', 'ngày') and sau2 in ('năm', 'ngày')):
            break                                             # "… Bảng Sinh năm: 1963": tên dừng trước chữ "Sinh"; "Văn Năm sinh năm" thì Năm là tên
        out.append(w)
        het = b
        if len(out) == 6:
            break
    return ' '.join(out) if len(out) >= 2 else ''


def _la_ten(v):
    # dòng chỉ gồm 2-5 chữ viết hoa đầu (họ tên đứng một mình): người ký, không phải thông tin của hồ sơ
    return bool(re.fullmatch(r"[^\W\d_]+(?: [^\W\d_]+){1,4}", v)) and all(w[0].isupper() for w in v.split())


def _ten2_ok(s, a, b):
    w = s[a:b].split()
    return bool(w) and w[-1].lower() in ('ông', 'bà') and s[b:b + 1].isupper()


def _ngay_tu(s):
    m = re.search(r'(\d{1,2})\s*[/.\-]\s*(\d{1,2})\s*[/.\-]\s*(\d{4})', s)
    if m:
        return '%02d/%02d/%s' % (int(m.group(1)), int(m.group(2)), m.group(3))
    m = re.search(r'(?<!\d)(1[89]\d\d|20\d\d)(?!\d)', s)
    return m.group(1) if m else ''


def _dia_chi(s, bd=False):
    s = _KDD.sub(' ', s)
    if bd:
        s = re.split(r'\s*(?:theo (?:mã )?hồ sơ|theo mã|theo hợp đồng|theo HĐ|theo quyết định|theo văn bản|do sáp nhập|[;|])', s, maxsplit=1, flags=re.I)[0]
    return _gon(s)


def _doan_dat(s):
    """'Đất ở tại nông thôn 400,0m²; Đất trồng cây lâu năm 3173,2m²' -> [(tên loại đất, diện tích hoặc '')]."""
    out = []
    for d in re.split(r'[;|]|,\s*-\s+|\s+-\s+(?=[ĐD])|(?<=\S)\s+(?=Đất\s)', _KDD.sub(' ', s)):
        cuoi = 0
        for m in re.finditer(r'(\d[\d.,]*\d|\d)\s*m\s*[2²]?(?![^\W\d_])', d, re.I):
            ten = _gon(d[cuoi:m.start()])
            cuoi = m.end()
            if ten and re.search(r'[^\W\d_]', ten):
                out.append((ten, _so(m.group(1)) or ''))
        ten = _gon(d[cuoi:])
        if ten and re.search(r'[^\W\d_]{2}', ten):
            m = re.search(r'[:\s](\d[\d.,]*)\s*$', ten)
            out.append((_gon(ten[:m.start()]), _so(m.group(1)) or '') if m else (ten, ''))
    return out


def _phat(ma, s, phan, kind):
    """Giá trị thô s sau nhãn `ma` -> danh sách mục."""
    bd = phan == 'bd'
    if ma in ('dc_tt', 'dc', 'dc_thua', 'tai'):
        v = _dia_chi(s, bd)
        if len(v) < 3 or not re.search(r'[^\W\d_]{2}', v):
            return []
        if ma == 'dc_tt':
            cot = 'Q' if bd else 'L'
        elif ma == 'dc':
            cot = 'Q' if bd else ('L' if phan in ('nguoi', 'the') else 'X')
        else:
            cot = 'X'
        return [['o', cot, _NHAN_COT[cot], v, 0]]
    if ma == 'md':
        out, n_dt, n_ld = [], 0, 0
        for ten, dt in _doan_dat(s):
            m = re.search(r'["“(]\s*([A-Z]{3})\s*["”)]', ten)
            if dt:
                out.append(['o', ('AA', 'AF', 'AK', '')[min(n_dt, 3)], re.sub(r'\s*["“(]\s*[A-Z]{3}\s*["”)]', '', ten).strip(' :') or 'Diện tích', dt, 0])
                n_dt += 1
            elif len(ten) >= 2:
                out.append(['o', ('Z', 'AE', 'AJ', '')[min(n_ld, 3)], 'Loại đất', m.group(1) if m else ten, 0])
                n_ld += 1
        return out
    if ma == 'ng':
        out = []
        for d in re.split(r';', _KDD.sub(' ', s)):
            d = _gon(re.sub(r'\s*\d[\d.,]*\s*m\s*[2²]?\s*[.,]?\s*$', '', _gon(d), flags=re.I))
            if len(d) >= 6 and len(out) < 3:
                out.append(['o', ('AB', 'AG', 'AL')[len(out)], 'Nguồn gốc', d, 0])
        return out
    if ma == 'th':
        v = _gon(s)
        return [['o', '', 'Thời hạn', v, 0]] if len(v) >= 3 else []
    if ma == 'gc':
        v = _gon(s)
        return [['o', '', 'Ghi chú', v, 0]] if len(v) >= 6 and kd(v) not in ('KHONG', 'KHONG CO') else []
    return []


def _doc(lines, kind, chi_nhan_ra):
    kq = []
    phan = 'the' if kind != 'gcn' else 'nguoi'
    cho = []            # nhãn chưa có giá trị, chờ dòng sau
    mo = None           # mục nhiều dòng đang mở: {'ma', 'parts', 'at', 'n', 'con'}
    sau_ky = 0
    dau_bang = None
    cho_vs = 0          # vừa gặp dòng "Vào sổ cấp giấy chứng nhận" (giấy mẫu cũ): số ở một trong mấy dòng sau
    sau_nguoi = False   # dòng trước là dòng tên người (giấy mẫu cũ ghi địa chỉ ngay dòng dưới, không có nhãn)
    bd = None           # mục biến động đang gom (các dòng của một lần thay đổi)

    def xong_bd():
        nonlocal bd
        parts, bd = bd, None
        if not parts:
            return
        v = _gon(' '.join(parts))
        Kv = kd(v)
        if len(v) < 12 or (_BD_TC.search(Kv) and not _BD_CQ.search(Kv)):      # thế chấp / xoá thế chấp: Excel không có cột
            return
        kq.append(['k', 'Biến động', v])
        chuyen = bool(re.search(r'CHUYEN NHUONG|TANG CHO|THUA KE|CHUYEN QUYEN', Kv))
        for khoa, ly_do in _LY_DO:
            if khoa in Kv:
                kq.append(['o', 'R', _NHAN_COT['R'], ly_do, 2])
                break
        ds = _nhan_dong(v, Kv)
        for m in re.finditer(r'(?<![A-Z0-9])DIA CHI\s+(?=\S)', Kv):
            if not any(a <= m.start() < b for a, b, _ma in ds):
                ds.append((m.start(), m.end(), 'dc'))
        ds.sort()
        for i, (a, b, ma) in enumerate(ds):
            c = ds[i + 1][0] if i + 1 < len(ds) else len(v)
            if ma in ('ten', 'ten2'):
                t = _ten_tu(v[b:c])
                if t:
                    cot = 'O' if chuyen else 'H'
                    kq.append(['o', cot, _NHAN_COT[cot], t, 2])
            elif ma == 'id':
                m = re.search(r'\d(?:[ .]?\d){8,11}', v[b:c])
                g = re.sub(r'\D', '', m.group(0)) if m else ''
                if g:
                    cot = 'P' if chuyen else ('I' if len(g) == 12 else 'AZ')
                    kq.append(['o', cot, _NHAN_COT[cot], g, 2])
            elif ma == 'sinh':
                g = _ngay_tu(v[b:c])
                if g:
                    kq.append(['o', '', 'Năm sinh', g, 2])
            elif ma in ('dc_tt', 'dc'):
                g = _dia_chi(v[b:c], True)
                if len(g) >= 6:
                    cot = 'Q' if chuyen else 'L'
                    kq.append(['o', cot, _NHAN_COT[cot], g, 2])

    def them(cot, nhan, v):
        if v:
            kq.append(['o', cot, nhan or _NHAN_COT.get(cot, ''), v, 0])

    def mot_nhan(ma, raw, K_raw):
        """Xử lý một nhãn + phần chữ sau nó. Trả True nếu nhãn còn chờ giá trị ở dòng sau."""
        nonlocal mo
        bd = phan == 'bd'
        if ma in ('ten', 'ten2'):
            t = _ten_tu(raw)
            if t:
                them('O' if bd else 'H', None, t)
            return not t and ma == 'ten' and not _gon(raw)
        if ma == 'sinh':
            v = _ngay_tu(raw)
            if v:
                them('' if bd else 'J', 'Ngày sinh' if '/' in v else 'Năm sinh', v)
            return not v and not re.search(r'\d', raw)
        if ma == 'id':
            m = re.search(r'\d(?:[ .]?\d){8,11}', raw)
            v = re.sub(r'\D', '', m.group(0)) if m else ''
            if v:
                cot = 'P' if bd else ('I' if kind != 'gcn' or len(v) == 12 else 'AZ')
                them(cot, None, v)
            return not v and not _gon(raw)
        if ma == 'gioi':
            m = re.search(r'(?<![A-Z])(NAM|NU)(?![A-Z])', K_raw)
            if m:
                them('K', None, 'Nam' if m.group(1) == 'NAM' else 'Nữ')
            return not m
        if ma in ('thua', 'to'):
            m = re.match(r'[\s.:|]*(\d{1,5})(?![\d.,]*\d\s*m)', raw)
            if m:
                them('U' if ma == 'thua' else 'T', None, m.group(1))
            return False
        if ma in ('dt', 'dt_tong', 'qsd'):
            v = _so(re.split(r'\(\s*bằng chữ', raw, maxsplit=1, flags=re.I)[0][:40])
            if v and re.match(r'[\s.:|(]*\d', raw):
                them('', 'Tổng diện tích' if ma == 'dt_tong' else 'Diện tích thửa', v)
            return False
        if ma == 'vs':
            r = kd(_KDD.sub(' ', raw))
            m = re.match(r'[\s.:]*([A-Z]{1,3})?[\s.]*(\d{3,6})(?!\d)', r) or re.search(r'()(?<!\d)(\d{4,6})(?!\d)', r)
            if m:
                them('E', None, ((m.group(1) + ' ') if m.group(1) else '') + m.group(2))
            return False
        if ma == 'ph':
            m = re.match(r'[\s.:]*([A-Z]{1,2})\s?(\d{6,8})', K_raw)
            if m:
                them('C', None, m.group(1) + ' ' + m.group(2))
            return False
        if ma in ('bo', 'bo1'):
            return ma == 'bo1' and not _gon(raw)
        if ma in _NHIEU_DONG:
            ds = _phat(ma, raw, phan, kind)
            mo = {'ma': ma, 'parts': [raw], 'at': len(kq), 'n': len(ds), 'con': _NHIEU_DONG[ma] if kind == 'gcn' else 1}
            kq.extend(ds)
            return ma in ('dc_tt', 'dc', 'dc_thua', 'gc') and not _gon(raw)
        return False

    for s in lines:
        s = unicodedata.normalize('NFC', s).strip()
        if not s:
            continue
        K = kd(s)
        doi = next((ten for ten, rx in _PHAN if rx.search(K)), None)
        if doi and kind == 'gcn':
            xong_bd()
            phan, cho, mo, dau_bang = doi, [], None, None
            continue
        if phan == 'het':
            continue
        if kind == 'gcn' and re.match(r'^VAO SO CAP GIAY CHUNG NHAN\D*$', K):
            cho_vs, mo, cho = 3, None, []
            continue
        if cho_vs:
            cho_vs -= 1
            m = re.match(r'^SO\W*(\d{3,6})(?!\d)', re.sub(r'(?<=\d)\.(?=\d)', '', K))
            if m:
                cho_vs = 0
                them('E', None, m.group(1))
                continue
        noi_dc = bool(mo and mo['ma'] in _DIA_CHI and mo['con'] > 0 and _DON_VI.match(K) and len(K) < 40)
        if not noi_dc and (_BO.search(K) or _TIEU_DE.search(K) or (len(K) <= 40 and ':' not in K and _SODO.search(K))):
            if not _SODO.search(K):
                xong_bd()
            mo, cho = None, []
            continue
        if _KY.search(K) and len(K) < 70 and not re.search(r'\d{3}', K):
            sau_ky, mo, cho = 2, None, []
            continue
        if sau_ky:
            sau_ky -= 1
            if _la_ten(_gon(s)):
                continue                                      # tên người ký
            sau_ky = 0
        m = _SERI.match(K) if kind == 'gcn' else None
        if m:
            mo, cho = None, []
            them('C', None, m.group(1) + ' ' + m.group(2))
            continue
        if phan == 'bd' and not chi_nhan_ra:
            cap = [x for x in _nhan_dong(s, K) if x[2] in ('vs', 'ph')]
            if cap:                                           # dòng cấp giấy lạc vào phần này (OCR đọc lệch thứ tự)
                for a, b, ma in cap:
                    mot_nhan(ma, s[b:], K[b:])
                continue
            m = _BD_NGAY.match(K)
            if m:
                kq.append(['o', '', 'Ngày', '%02d/%02d/%s' % (int(m.group(1)), int(m.group(2)), m.group(3)), 0])
                continue
            o = [c.strip() for c in s.split('|')]
            co_ngay = len(o) >= 3 and bool(_NGAY_TD.match(_gon(o[0])))
            nd = o[1] if co_ngay else o[0]
            g = _gon(nd)
            if not g or _NGAY_TD.match(g):
                continue                                      # dòng chỉ có ô bên phải (ngày xác nhận, chữ ký)
            if co_ngay or _BD_DAU.search(kd(g)):
                xong_bd()
                bd = [nd]
            elif bd is not None:
                bd.append(nd)
            elif len(g) >= 25 and len(g.split()) >= 5:
                bd = [nd]
            continue
        if '|' in s and kind == 'gcn' and phan != 'bd':
            Ko = [kd(c) for c in s.strip().split('|')]
            if sum(1 for c in Ko if re.search(r'TO BAN DO|SO TO|THUA|DIEN TICH|MUC DICH|THOI HAN', c)) >= 3:
                dau_bang = [next(((cot, ten) for cot, ten, rx in _COT_BANG if re.search(rx, c)), ('', '')) for c in Ko]
                phan, mo, cho = 'thua', None, []
                continue
        ds = _nhan_dong(s, K)
        if kind != 'gcn' and not ds and re.match(r'^SO\s*:?\s*\d{9,12}\b', K):
            ds = [(0, 2, 'id')]
        if not ds:
            if cho:                                           # giá trị của nhãn ở dòng trên
                for ma in cho:
                    mot_nhan(ma, s, K)
                cho = []
                continue
            if mo and mo['con'] > 0 and re.search(r'[^\W\d_]{2}', s) and not ('|' in s and kind == 'gcn' and phan != 'bd') \
                    and not re.match(r'^\(?[a-zđ\d]{1,2}[).]\s', s) and not _NGAY_TD.match(s) \
                    and not (mo['ma'] in ('dc_tt', 'dc', 'dc_thua', 'tai') and kind == 'gcn'
                             and re.search(r'TINH [A-Z]+ [A-Z]+\W*$|THANH PHO [A-Z]+ [A-Z]+\W*$', kd(' '.join(mo['parts'])))):
                mo['con'] -= 1
                cuoi = mo['parts'][-1].rstrip()
                noi = ', ' if _gon(cuoi) and not cuoi.endswith((',', '-', '–')) and (kind != 'gcn' or (mo['ma'] in _DIA_CHI and _DON_VI.match(K))) else ' '
                mo['parts'].append(noi + s)
                moi = _phat(mo['ma'], ''.join(mo['parts']), phan, kind)
                kq[mo['at']:mo['at'] + mo['n']] = moi
                mo['n'] = len(moi)
                continue
            mo_giu, mo = mo, None
            if chi_nhan_ra:
                continue
            if '|' in s and phan == 'thua':
                o = [c.strip() for c in s.strip().split('|')]
                hang = []
                for i, c in enumerate(o):
                    c = _gon(c)
                    if not c or c in ('-', '–', '—'):
                        continue
                    cot, ten = dau_bang[i] if dau_bang and i < len(dau_bang) and abs(len(dau_bang) - len(o)) <= 1 else ('', '')
                    if cot == 'AA':
                        c = _so(c) or c
                    hang.append([(cot + ' · ' + ten) if cot else ten, c])
                if hang:
                    kq.append(['b', hang])
                continue
            if phan in ('sodo', 'the'):
                continue
            v = _gon(s)
            if sau_nguoi and phan == 'nguoi' and len(v) >= 8 and (_DAU_DC.match(K) or v.count(',') >= 2) and not re.search(r'\d{4}', v):
                sau_nguoi = False
                them('L', None, v)
                mo = {'ma': 'dc_tt', 'parts': [s], 'at': len(kq) - 1, 'n': 1, 'con': 1}
                continue
            sau_nguoi = False
            if len(v) < 12 or len(v.split()) < 3 or not re.search(r'[^\W\d_]{2,}\s+[^\W\d_]{2,}', v) or _la_ten(v) \
                    or re.fullmatch(r'[Il1|\s\d.,\-]+', v):
                mo = mo_giu                                   # số đo trên sơ đồ, mã lưu trữ, chữ rời (trang đọc hỏng), tên người ký: bỏ qua
                continue
            kq.append(['k', '', v])
            continue
        # ---- dòng có nhãn
        mo, cho, mo_i = None, [], -1
        sau_nguoi = any(x[2] in ('ten', 'ten2', 'sinh', 'id') for x in ds) and not any(x[2] in _DIA_CHI for x in ds)
        if phan == 'nguoi' and any(x[2] in ('thua', 'to', 'md', 'ng', 'th', 'dt', 'dc_thua') for x in ds):
            phan = 'thua'
        for i, (a, b, ma) in enumerate(ds):
            c = ds[i + 1][0] if i + 1 < len(ds) else len(s)
            if ma == 'ngay':
                if phan != 'bd' and kind == 'gcn':
                    g = re.findall(r'\d+', K[a:b])
                    them('D', None, '%02d/%02d/%s' % (int(g[0]), int(g[1]), g[2]))
                continue
            if ma == 'dc' and re.match(r'^\W*(?:[A-ZD]\s*[).]|\d+\s*[.)]|[-+])\s*$', K[:a] or 'x'):
                ma = 'dc_thua'                                # "b) Địa chỉ:", "e. Địa chỉ:", "- Địa chỉ:" = địa chỉ thửa đất
            if ma == 'bo' and K[a:b].lstrip().startswith('TAI') and a == 0 and phan != 'the':
                ma = 'tai'                                    # "Tại: Thôn Triệu - Xã Đan Hội" (giấy mẫu cũ) = nơi có đất
            truoc = mo
            if mot_nhan(ma, s[b:c], K[b:c]):
                cho.append(ma)
            if mo is not truoc:
                mo_i = i
        if mo is not None and mo_i != len(ds) - 1:
            mo = None
    xong_bd()
    return kq


@loi_rust.chon('loc_thong_tin')
def loc(text, focus=None, kind='gcn'):
    """Xem mô tả đầu file."""
    kq = []
    try:
        kq = _doc((text or '').split('\n'), kind, False)
    except Exception:  # noqa: BLE001
        pass
    try:
        if focus and kind == 'gcn':
            co = {(x[1], x[3]) for x in kq if x[0] == 'o'}
            them = [x for x in _doc(str(focus).split('\n'), kind, True) if x[0] == 'o' and x[1] in ('C', 'D', 'E')
                    and (x[1], x[3]) not in co]
            for x in them:
                x[4] = 1
            kq = them + kq
    except Exception:  # noqa: BLE001
        pass
    ngay_cap = {x[3] for x in kq if x[0] == 'o' and x[1] == 'D'}
    kq = [x for x in kq if not (x[0] == 'o' and x[1] == '' and x[2] == 'Ngày' and x[3] in ngay_cap)]
    out, co = [], set()
    for x in kq:                                              # bỏ mục lặp y hệt trong cùng trang (mục của câu biến động tính riêng)
        khoa = (x[0], x[1], x[3], x[4] == 2) if x[0] == 'o' else (x[0], str(x[1:]))
        if khoa in co:
            continue
        co.add(khoa)
        out.append(x)
    return out
