# -*- coding: utf-8 -*-
"""Lọc văn bản OCR của một trang (GCN / thẻ) thành danh sách "thông tin đưa được vào Excel" cho bảng Văn bản của khung ảnh
trang Rà soát OCR (19/11/2026, chuyển từ bản mở rộng Streamlit — người dùng 10/11/2026: "phần văn bản này, chỉ hiện những thông tin
có thể lấy vào Excel, mỗi cái 1 dòng, ấn vào 1 lần là copy được").

Tuyến trang ảnh (ui/api/routers/ra_soat_ocr_anh.py, trung_tam/routers/ra_soat_anh.py) gắn `filter_info` cho từng trang; khung ảnh
(ui/web/src/components/chung/ImageViewer.vue) vẽ bảng Văn bản từ đó — bấm một dòng là chép.

filter_info(text, focus, kind) -> danh sách mục, theo thứ tự trên trang:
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

VERSION = 1


def fold_upper(text):
    """Bỏ dấu + IN HOA, GIỮ NGUYÊN ĐỘ DÀI (mỗi ký tự ra đúng một ký tự): vị trí khớp trên chuỗi này dùng được cho chuỗi gốc."""
    chars = []
    for char in text:
        if char in 'Đđ':
            chars.append('D')
            continue
        base = unicodedata.normalize('NFD', char)[0]
        if unicodedata.category(base) == 'Mn':
            chars.append('*')
            continue
        upper = base.upper()
        chars.append(upper if len(upper) == 1 else base)
    return ''.join(chars)


def _number_text(text):
    """Số diện tích trong text -> dạng nhập được vào ô (chấm thập phân, không dấu nghìn): '3573,2' -> '3573.2',
    '1.410' -> '1410', '5,974.3' -> '5974.3'. Không có số -> None."""
    match = re.search(r'\d[\d.,]*', text or '')
    if not match:
        return None
    number = match.group(0).rstrip('.,')
    separator_count = number.count('.') + number.count(',')
    if '.' in number and ',' in number:
        separator_index = max(number.rfind('.'), number.rfind(','))
        number = re.sub(r'[.,]', '', number[:separator_index]) + '.' + number[separator_index + 1:]
    elif separator_count == 1:
        separator_index = max(number.find('.'), number.find(','))
        if len(number) - separator_index - 1 == 3 and separator_index <= 3 and number[0] != '0':      # 1.410 = một nghìn bốn trăm mười
            number = number[:separator_index] + number[separator_index + 1:]
        else:
            number = number[:separator_index] + '.' + number[separator_index + 1:]
    elif separator_count > 1:
        number = re.sub(r'[.,]', '', number)
    return number


_UNREADABLE_RE = re.compile(r'\[\s*không đọc được\s*\]', re.I)
_TRIM_CHARS = ' \t|:;,.-–—…'


def _tidy(text):
    return re.sub(r'\s+', ' ', _UNREADABLE_RE.sub(' ', text or '')).strip(_TRIM_CHARS).strip()


# ------------------------------------------------------------------ câu in sẵn, tiêu đề, chữ ký: bỏ
_SKIP_RE = re.compile('|'.join([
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
_MAP_LABEL_RE = re.compile(r'^(TIM )?DUONG\b|^MUONG\b|^CHI GIOI\b|^GIAO THONG$|^HANH LANG\b|^NGO\b|^KENH\b|^RANH\b|^AO\b|^BO\b|^SONG\b|^SUOI\b|'
                   r'^QL\W|^TL\W|^DT\W|^[A-Z]{3}(\+[A-Z]{3})*$|^[A-Z]{3}(\+[A-Z]{3})*\s+\d')
# tiêu đề phần -> đổi "phần đang đọc" (dòng tiêu đề không hiện)
_SECTIONS = [
    ('het', re.compile(r'CAN CHU Y')),                                    # lời dặn cuối trang: bỏ tới hết trang
    ('bd', re.compile(r'NHUNG THAY DOI SAU KHI CAP|NOI DUNG THAY DOI VA CO SO PHAP LY|^TRANG BO SUNG')),
    ('nguoi', re.compile(r'NGUOI SU DUNG DAT, CHU SO HUU|TEN NGUOI SU DUNG DAT|^CONG HOA XA HOI|^GIAY CHUNG NHAN$|^CHUNG NHAN$')),
    ('thua', re.compile(r'THUA DAT, NHA O VA TAI SAN|THONG TIN THUA DAT|THUA DAT DUOC QUYEN SU DUNG|'
                        r'^(\d+|[IVX]+)\s*[.-]\s*THUA DAT\s*:?$|^THEO BANG LIET KE')),
    ('sodo', re.compile(r'SO DO THUA DAT')),
]
_HEADING_RE = re.compile(r'^(I|II|III|IV|V|VI|VII)\s*[-.]\s*\S|^\d\s*[.-]\s*(THONG TIN|SO DO|NHUNG THAY DOI|NGUOI SU DUNG)')
_SIGNER_RE = re.compile(r'^(TM|KT|K/T|K\.T|TUQ|TL)?[.\s]*(UY BAN NHAN DAN|UBND|CHU TICH|PHO CHU TICH|GIAM DOC|PHO GIAM DOC|'
                 r'CHI NHANH( VAN PHONG)?|VAN PHONG( DANG KY)?|DANG KY DAT DAI|SO TAI NGUYEN|PHONG TAI NGUYEN)\b')
_SERIAL_RE = re.compile(r'^(?:SO\s*)?([A-Z]{1,2})\s?(\d{6,8})\s*\.?$')
_DATE_CELL_RE = re.compile(r'^\d{1,2}\s*[./-]\s*\d{1,2}\s*[./-]\s*\d{2,4}$')

# ------------------------------------------------------------------ nhãn (tìm trên chuỗi bỏ dấu IN HOA)
_LABEL_BOUNDARY = r'(?<![A-Z0-9])'
_LABEL_SEP = r'\s*[:|]*\s*(?:\|\s*)?'          # sau nhãn: dấu hai chấm / gạch bảng tùy có
_LABEL_SEP_REQUIRED = r'\s*[:|]+\s*(?:\|\s*)?'         # … bắt buộc có
_LABELS = [
    # người
    ('ten', _LABEL_BOUNDARY + r'(?:HO\s+)?(?:ONG|BA)(?:\s*\(\s*BA\s*\))?' + _LABEL_SEP_REQUIRED),
    ('ten2', _LABEL_BOUNDARY + r'(?:HO\s+)?(?:ONG|BA)\s+(?=\S)'),
    ('ten', r'HO,? CHU DEM VA TEN KHAI SINH\s*/\s*FULL NAME\s*:?\s*|HO VA TEN(?:\s*/\s*FULL NAME)?\s*:?\s*|' + _LABEL_BOUNDARY + r'HO TEN\s*:\s*'),
    ('sinh', _LABEL_BOUNDARY + r'(?:NGAY, THANG, NAM SINH|NGAY SINH|SINH NGAY|NAM SINH|SINH NAM)(?:\s*/\s*DATE OF BIRTH)?' + _LABEL_SEP),
    ('id', r'SO DINH DANH CA NHAN\s*/\s*PERSONAL IDENTIFICATION NUMBER\s*:?\s*|SO\s*/\s*NO\b\.?\s*:?\s*'),
    ('id', _LABEL_BOUNDARY + r'(?:SO\s+)?(?:CAN CUOC CONG DAN|CAN CUOC|CCCD|CMTND|CMND|CHUNG MINH NHAN DAN)(?:\s+SO)?' + _LABEL_SEP),
    ('gioi', _LABEL_BOUNDARY + r'GIOI TINH(?:\s*/\s*SEX)?\s*:?\s*'),
    ('dc_tt', _LABEL_BOUNDARY + r'(?:DIA CHI THUONG TRU|DI CHI THUONG TRU|HO KHAU THUONG TRU|NOI DKHK THUONG TRU|NOI THUONG TRU|NOI CU TRU|'
                   r'THUONG TRU TAI|DIA CHI TAI|TRU TAI)(?:\s*/\s*PLACE OF RESIDENCE)?' + _LABEL_SEP),
    ('dc_thua', _LABEL_BOUNDARY + r'DIA CHI THUA DAT' + _LABEL_SEP),
    ('dc', _LABEL_BOUNDARY + r'DIA CHI' + _LABEL_SEP_REQUIRED),
    # thửa
    ('thua', _LABEL_BOUNDARY + r'(?:THUA DAT SO|THUA SO|SO THUA)' + _LABEL_SEP),
    ('to', _LABEL_BOUNDARY + r'(?:TO BAN DO SO|SO TO BAN DO)' + _LABEL_SEP),
    ('dt_tong', _LABEL_BOUNDARY + r'TONG DIEN TICH\s*:?\s*'),
    ('dt', _LABEL_BOUNDARY + r'DIEN TICH' + _LABEL_SEP_REQUIRED),
    ('qsd', r'DUOC QUYEN SU DUNG[\s.(]*(?=\d)'),
    ('md', _LABEL_BOUNDARY + r'(?:MUC DICH SU DUNG(?: DAT)?|LOAI DAT)' + _LABEL_SEP_REQUIRED),
    ('th', _LABEL_BOUNDARY + r'THOI HAN SU DUNG(?: DAT)?' + _LABEL_SEP_REQUIRED),
    ('ng', _LABEL_BOUNDARY + r'NGUON GOC SU DUNG(?: DAT)?' + _LABEL_SEP_REQUIRED),
    ('gc', _LABEL_BOUNDARY + r'GHI CHU\s*:?\s*'),
    # cấp giấy
    ('vs', _LABEL_BOUNDARY + r'(?:SO VAO SO(?: CAP)?(?: GIAY CHUNG NHAN(?: QUYEN SU DUNG DAT)?| GCN| GIAY)?|'
                r'VAO SO CAP GIAY CHUNG NHAN(?: QUYEN SU DUNG DAT)?\s*\.*\s*SO)\s*[:.]*\s*'),
    ('ph', _LABEL_BOUNDARY + r'SO PHAT HANH(?: GCN)?\s*:?\s*'),
    ('ngay', _LABEL_BOUNDARY + r'NGAY\s*\.*\s*\d{1,2}\s*\.*\s*THANG\s*\.*\s*\d{1,2}\s*\.*\s*NAM\s*\.*\s*\d{4}'),
    # có trên giấy nhưng không có cột trong Excel: bỏ (kèm giá trị)
    ('bo1', r'QUOC TICH(?:\s*/\s*NATIONALITY)?\s*:?\s*|QUE QUAN(?:\s*/\s*PLACE OF ORIGIN)?\s*:?\s*|'
            r'DAC DIEM NHAN DANG(?:\s*/\s*PERSONAL IDENTIFICATION)?\s*:?\s*|NOI DANG KY KHAI SINH(?:\s*/\s*PLACE OF BIRTH)?\s*:?\s*|'
            r'NGAY, THANG, NAM CAP(?:\s*/\s*DATE OF ISSUE)?\s*:?\s*|NGAY, THANG, NAM HET HAN(?:\s*/\s*DATE OF EXPIRY)?\s*:?\s*|'
            r'NGUYEN QUAN\s*:?\s*'),
    ('bo', r'^\W*(?:(?:\d+|[A-ZD])\s*[.)])?\s*(?:NHA O|CONG TRINH XAY DUNG KHAC|RUNG SAN XUAT LA RUNG TRONG|CAY LAU NAM)\s*:\s*'),
    ('bo', r'CO GIA TRI DEN\s*:?\s*|NGAY, THANG, NAM\s*/\s*DATE, MONTH, YEAR\s*:?\s*|DAN TOC\s*:\s*|TON GIAO\s*:\s*|'
           + _LABEL_BOUNDARY + r'CAP NGAY' + _LABEL_SEP + '|' + _LABEL_BOUNDARY + r'TAI\s*[:|]\s*(?:\|\s*)?|BANG CHU\s*:\s*|QUYET DINH SO\s*:?\s*|' + _LABEL_BOUNDARY + r'QD SO\s*:?\s*|'
           r'HINH THUC SU DUNG' + _LABEL_SEP + r'|(?:^|[+\-–])\s*SU DUNG (?:RIENG|CHUNG)\s*:\s*|TONG SO THUA\s*:?\s*|'
           r'DIEN TICH XAY DUNG\s*:?\s*|DIEN TICH SAN\s*:?\s*|DIEN TICH CO RUNG\s*:?\s*|KET CAU(?: CHU YEU)?\s*:\s*|'
           r'CAP \(\s*HANG\s*\)\s*:?\s*|CAP CONG TRINH\s*:?\s*|HINH THUC SO HUU\s*:?\s*|SO TANG\s*:\s*|NAM HOAN THANH XAY DUNG\s*:?\s*|THOI HAN SO HUU\s*:?\s*|'
           r'TEN CONG TRINH\s*:?\s*|HANG MUC CONG TRINH\s*:?\s*|NGUON GOC TAO LAP\s*:?\s*|'
           r'THONG TIN TAI SAN GAN LIEN VOI DAT\s*:?\s*|TAI SAN GAN LIEN VOI DAT\s*:?\s*'),
]
_LABELS = [(code, re.compile(pattern_src)) for code, pattern_src in _LABELS]
_MULTILINE_LIMITS = {'dc_tt': 2, 'dc_thua': 2, 'dc': 2, 'tai': 2, 'md': 2, 'th': 2, 'ng': 3, 'gc': 3}
_ADDRESS_CODES = ('dc_tt', 'dc', 'dc_thua', 'tai')
_ADMIN_UNIT_RE = re.compile(r'^(HUYEN|TINH|THANH PHO|THI XA|THI TRAN|XA|PHUONG)\b')
_ADDRESS_START_RE = re.compile(r'^(THON|XOM|XA|KHU|TO|BAN|LANG|PHO|AP|DOI|SO NHA|THI TRAN|PHUONG)\b')
_NOT_NAME_WORDS = {'cccd', 'cmnd', 'cmtnd', 'số', 'địa', 'căn'}       # so chữ CÓ DẤU (viết thường): "Số CMND", "Địa chỉ", "Căn cước"
_BIRTH_PAIRS = {('sinh', 'năm'), ('sinh', 'ngày'), ('năm', 'sinh'), ('ngày', 'sinh')}
_TABLE_COLUMNS = [('T', 'Tờ', r'TO BAN DO|SO TO'), ('U', 'Thửa', r'THUA'), ('AA', 'Diện tích', r'DIEN TICH'), ('', 'Hình thức', r'HINH THUC'),
             ('Z', 'Loại đất', r'MUC DICH|LOAI DAT'), ('', 'Thời hạn', r'THOI HAN'), ('AB', 'Nguồn gốc', r'NGUON GOC'),
             ('', 'Ghi thêm', r'GHI THEM|GHI CHU')]
_CHANGE_START_RE = re.compile(r'^[\s.\-]*(THE CHAP|XOA|GIAI CHAP|DANG KY|XAC NHAN|CHUYEN|TANG CHO|(DE )?THUA KE|NHAN |NOI DUNG|DINH CHINH|'
                     r'NGUOI SU DUNG DAT|CHU SU DUNG|THAY DOI|CAP DOI|TACH|HOP THUA|THU HOI|GIA HAN|DA |DOI TEN|GOP VON)')
_CHANGE_DATE_RE = re.compile(r'^(?:[A-Z .]{2,20},\s*)?NGAY\s*\.*\s*(\d{1,2})\s*\.*\s*THANG\s*\.*\s*(\d{1,2})\s*\.*\s*NAM\s*\.*\s*(\d{4})\W*$')
_MORTGAGE_RE = re.compile(r'THE CHAP|GIAI CHAP|BAO LANH')
_TRANSFER_RE = re.compile(r'CHUYEN NHUONG|TANG CHO|THUA KE|CHUYEN QUYEN|DINH CHINH|DOI TEN|THAY DOI')
_REASONS = [('CHUYEN NHUONG', 'Chuyển nhượng'), ('TANG CHO', 'Tặng cho'), ('THUA KE', 'Thừa kế')]
_COLUMN_LABELS = {'H': 'Họ tên', 'O': 'Người SD mới', 'J': 'Năm sinh', 'I': 'CCCD', 'AZ': 'CMND', 'P': 'CCCD người mới', 'K': 'Giới tính',
             'L': 'Thường trú', 'Q': 'Địa chỉ người mới', 'X': 'Địa chỉ thửa', 'U': 'Thửa', 'T': 'Tờ', 'AA': 'Diện tích',
             'C': 'Số phát hành', 'D': 'Ngày cấp', 'E': 'Số vào sổ', 'Z': 'Loại đất', 'AB': 'Nguồn gốc', 'R': 'Lý do'}


def _find_labels(folded):
    """[(đầu, cuối, mã nhãn)] không chồng nhau, theo thứ tự trên dòng (trùng chỗ: nhãn bắt đầu trước, rồi dài hơn)."""
    entries = []
    for code, pattern in _LABELS:
        for match in pattern.finditer(folded):
            if match.end() > match.start():
                entries.append((match.start(), -(match.end() - match.start()), match.end(), code))
    entries.sort()
    labels, covered = [], 0
    for start, _negative_length, end, code in entries:
        if start >= covered:
            labels.append((start, end, code))
            covered = end
    return labels


def _line_labels(text, folded):
    # nhãn trên một dòng, đã bỏ các chỗ khớp nhầm
    labels, has_id = [], False
    for item in _find_labels(folded):
        start, end, code = item
        if code == 'ten2' and not _honorific_name_ok(text, start, end):
            continue
        if code == 'sinh':                                      # "… Văn Năm sinh năm 1960": chữ "Năm" đầu là tên, nhãn là "sinh năm"
            birth_match = re.match(r'(?:NAM|NGAY)\s+SINH\s+(?:NAM|NGAY)\b\s*:?\s*', folded[start:])
            if birth_match:
                start, end = start + folded[start:].index('SINH'), start + birth_match.end()
                item = (start, end, code)
        if code == 'bo' and re.match(r'\s*(CAP NGAY|TAI)\b', folded[start:end]) and not (has_id or (start == 0 and folded[start:end].lstrip().startswith('TAI'))):
            continue
        has_id = has_id or code == 'id'
        labels.append(item)
        if code == 'gc':
            break
    return labels


def _name_from(text):
    """Họ tên ở đầu text (các chữ viết hoa liền nhau, 2–6 chữ) hoặc ''."""
    text = re.sub(r'^[\s:|]*(?:(?:ông|bà|Ông|Bà|ÔNG|BÀ)\s+)?', '', text)
    words = [(match.start(), match.end(), match.group(2)) for match in re.finditer(r'(\s*)([^\W\d_]+)', text)]
    name_words, expected = [], 0
    for index, (start, end, word) in enumerate(words):
        if start != expected or not word[0].isupper() or word.lower() in _NOT_NAME_WORDS:
            break
        next_word = words[index + 1][2].lower() if index + 1 < len(words) and words[index + 1][0] == end else ''
        second_next_word = words[index + 2][2].lower() if index + 2 < len(words) and words[index + 2][0] == words[index + 1][1] else ''
        if (word.lower(), next_word) in _BIRTH_PAIRS and not (word.lower() in ('năm', 'ngày') and second_next_word in ('năm', 'ngày')):
            break                                             # "… Bảng Sinh năm: 1963": tên dừng trước chữ "Sinh"; "Văn Năm sinh năm" thì Năm là tên
        name_words.append(word)
        expected = end
        if len(name_words) == 6:
            break
    return ' '.join(name_words) if len(name_words) >= 2 else ''


def _is_name(value):
    # dòng chỉ gồm 2-5 chữ viết hoa đầu (họ tên đứng một mình): người ký, không phải thông tin của hồ sơ
    return bool(re.fullmatch(r"[^\W\d_]+(?: [^\W\d_]+){1,4}", value)) and all(word[0].isupper() for word in value.split())


def _honorific_name_ok(text, start, end):
    words = text[start:end].split()
    return bool(words) and words[-1].lower() in ('ông', 'bà') and text[end:end + 1].isupper()


def _date_from(text):
    match = re.search(r'(\d{1,2})\s*[/.\-]\s*(\d{1,2})\s*[/.\-]\s*(\d{4})', text)
    if match:
        return '%02d/%02d/%s' % (int(match.group(1)), int(match.group(2)), match.group(3))
    match = re.search(r'(?<!\d)(1[89]\d\d|20\d\d)(?!\d)', text)
    return match.group(1) if match else ''


def _address_text(text, is_change=False):
    text = _UNREADABLE_RE.sub(' ', text)
    if is_change:
        text = re.split(r'\s*(?:theo (?:mã )?hồ sơ|theo mã|theo hợp đồng|theo HĐ|theo quyết định|theo văn bản|do sáp nhập|[;|])', text, maxsplit=1, flags=re.I)[0]
    return _tidy(text)


def _land_parts(text):
    """'Đất ở tại nông thôn 400,0m²; Đất trồng cây lâu năm 3173,2m²' -> [(tên loại đất, diện tích hoặc '')]."""
    out = []
    for segment in re.split(r'[;|]|,\s*-\s+|\s+-\s+(?=[ĐD])|(?<=\S)\s+(?=Đất\s)', _UNREADABLE_RE.sub(' ', text)):
        last_end = 0
        for match in re.finditer(r'(\d[\d.,]*\d|\d)\s*m\s*[2²]?(?![^\W\d_])', segment, re.I):
            name = _tidy(segment[last_end:match.start()])
            last_end = match.end()
            if name and re.search(r'[^\W\d_]', name):
                out.append((name, _number_text(match.group(1)) or ''))
        name = _tidy(segment[last_end:])
        if name and re.search(r'[^\W\d_]{2}', name):
            match = re.search(r'[:\s](\d[\d.,]*)\s*$', name)
            out.append((_tidy(name[:match.start()]), _number_text(match.group(1)) or '') if match else (name, ''))
    return out


def _emit(code, text, section, kind):
    """Giá trị thô text sau nhãn `code` -> danh sách mục."""
    is_change = section == 'bd'
    if code in ('dc_tt', 'dc', 'dc_thua', 'tai'):
        value = _address_text(text, is_change)
        if len(value) < 3 or not re.search(r'[^\W\d_]{2}', value):
            return []
        if code == 'dc_tt':
            column = 'Q' if is_change else 'L'
        elif code == 'dc':
            column = 'Q' if is_change else ('L' if section in ('nguoi', 'the') else 'X')
        else:
            column = 'X'
        return [['o', column, _COLUMN_LABELS[column], value, 0]]
    if code == 'md':
        items, area_count, land_count = [], 0, 0
        for name, area in _land_parts(text):
            match = re.search(r'["“(]\s*([A-Z]{3})\s*["”)]', name)
            if area:
                items.append(['o', ('AA', 'AF', 'AK', '')[min(area_count, 3)], re.sub(r'\s*["“(]\s*[A-Z]{3}\s*["”)]', '', name).strip(' :') or 'Diện tích', area, 0])
                area_count += 1
            elif len(name) >= 2:
                items.append(['o', ('Z', 'AE', 'AJ', '')[min(land_count, 3)], 'Loại đất', match.group(1) if match else name, 0])
                land_count += 1
        return items
    if code == 'ng':
        items = []
        for segment in re.split(r';', _UNREADABLE_RE.sub(' ', text)):
            segment = _tidy(re.sub(r'\s*\d[\d.,]*\s*m\s*[2²]?\s*[.,]?\s*$', '', _tidy(segment), flags=re.I))
            if len(segment) >= 6 and len(items) < 3:
                items.append(['o', ('AB', 'AG', 'AL')[len(items)], 'Nguồn gốc', segment, 0])
        return items
    if code == 'th':
        value = _tidy(text)
        return [['o', '', 'Thời hạn', value, 0]] if len(value) >= 3 else []
    if code == 'gc':
        value = _tidy(text)
        return [['o', '', 'Ghi chú', value, 0]] if len(value) >= 6 and fold_upper(value) not in ('KHONG', 'KHONG CO') else []
    return []


def _parse(lines, kind, labels_only):
    result = []
    section = 'the' if kind != 'gcn' else 'nguoi'
    pending = []            # nhãn chưa có giá trị, chờ dòng sau
    open_item = None           # mục nhiều dòng đang mở: {'ma', 'parts', 'at', 'n', 'con'}
    after_signer = 0
    table_header = None
    wait_serial = 0          # vừa gặp dòng "Vào sổ cấp giấy chứng nhận" (giấy mẫu cũ): số ở một trong mấy dòng sau
    after_person = False   # dòng trước là dòng tên người (giấy mẫu cũ ghi địa chỉ ngay dòng dưới, không có nhãn)
    change_parts = None           # mục biến động đang gom (các dòng của một lần thay đổi)

    def finish_change():
        nonlocal change_parts
        segments, change_parts = change_parts, None
        if not segments:
            return
        value = _tidy(' '.join(segments))
        folded_value = fold_upper(value)
        if len(value) < 12 or (_MORTGAGE_RE.search(folded_value) and not _TRANSFER_RE.search(folded_value)):      # thế chấp / xoá thế chấp: Excel không có cột
            return
        result.append(['k', 'Biến động', value])
        is_transfer = bool(re.search(r'CHUYEN NHUONG|TANG CHO|THUA KE|CHUYEN QUYEN', folded_value))
        for key, reason in _REASONS:
            if key in folded_value:
                result.append(['o', 'R', _COLUMN_LABELS['R'], reason, 2])
                break
        entries = _line_labels(value, folded_value)
        for match in re.finditer(r'(?<![A-Z0-9])DIA CHI\s+(?=\S)', folded_value):
            if not any(start <= match.start() < end for start, end, _code in entries):
                entries.append((match.start(), match.end(), 'dc'))
        entries.sort()
        for index, (start, end, code) in enumerate(entries):
            next_start = entries[index + 1][0] if index + 1 < len(entries) else len(value)
            if code in ('ten', 'ten2'):
                name = _name_from(value[end:next_start])
                if name:
                    column = 'O' if is_transfer else 'H'
                    result.append(['o', column, _COLUMN_LABELS[column], name, 2])
            elif code == 'id':
                match = re.search(r'\d(?:[ .]?\d){8,11}', value[end:next_start])
                found = re.sub(r'\D', '', match.group(0)) if match else ''
                if found:
                    column = 'P' if is_transfer else ('I' if len(found) == 12 else 'AZ')
                    result.append(['o', column, _COLUMN_LABELS[column], found, 2])
            elif code == 'sinh':
                found = _date_from(value[end:next_start])
                if found:
                    result.append(['o', '', 'Năm sinh', found, 2])
            elif code in ('dc_tt', 'dc'):
                found = _address_text(value[end:next_start], True)
                if len(found) >= 6:
                    column = 'Q' if is_transfer else 'L'
                    result.append(['o', column, _COLUMN_LABELS[column], found, 2])

    def add_item(column, label, value):
        if value:
            result.append(['o', column, label or _COLUMN_LABELS.get(column, ''), value, 0])

    def handle_label(code, raw, folded_raw):
        """Xử lý một nhãn + phần chữ sau nó. Trả True nếu nhãn còn chờ giá trị ở dòng sau."""
        nonlocal open_item
        is_change = section == 'bd'
        if code in ('ten', 'ten2'):
            name = _name_from(raw)
            if name:
                add_item('O' if is_change else 'H', None, name)
            return not name and code == 'ten' and not _tidy(raw)
        if code == 'sinh':
            value = _date_from(raw)
            if value:
                add_item('' if is_change else 'J', 'Ngày sinh' if '/' in value else 'Năm sinh', value)
            return not value and not re.search(r'\d', raw)
        if code == 'id':
            match = re.search(r'\d(?:[ .]?\d){8,11}', raw)
            value = re.sub(r'\D', '', match.group(0)) if match else ''
            if value:
                column = 'P' if is_change else ('I' if kind != 'gcn' or len(value) == 12 else 'AZ')
                add_item(column, None, value)
            return not value and not _tidy(raw)
        if code == 'gioi':
            match = re.search(r'(?<![A-Z])(NAM|NU)(?![A-Z])', folded_raw)
            if match:
                add_item('K', None, 'Nam' if match.group(1) == 'NAM' else 'Nữ')
            return not match
        if code in ('thua', 'to'):
            match = re.match(r'[\s.:|]*(\d{1,5})(?![\d.,]*\d\s*m)', raw)
            if match:
                add_item('U' if code == 'thua' else 'T', None, match.group(1))
            return False
        if code in ('dt', 'dt_tong', 'qsd'):
            value = _number_text(re.split(r'\(\s*bằng chữ', raw, maxsplit=1, flags=re.I)[0][:40])
            if value and re.match(r'[\s.:|(]*\d', raw):
                add_item('', 'Tổng diện tích' if code == 'dt_tong' else 'Diện tích thửa', value)
            return False
        if code == 'vs':
            folded_text = fold_upper(_UNREADABLE_RE.sub(' ', raw))
            match = re.match(r'[\s.:]*([A-Z]{1,3})?[\s.]*(\d{3,6})(?!\d)', folded_text) or re.search(r'()(?<!\d)(\d{4,6})(?!\d)', folded_text)
            if match:
                add_item('E', None, ((match.group(1) + ' ') if match.group(1) else '') + match.group(2))
            return False
        if code == 'ph':
            match = re.match(r'[\s.:]*([A-Z]{1,2})\s?(\d{6,8})', folded_raw)
            if match:
                add_item('C', None, match.group(1) + ' ' + match.group(2))
            return False
        if code in ('bo', 'bo1'):
            return code == 'bo1' and not _tidy(raw)
        if code in _MULTILINE_LIMITS:
            emitted = _emit(code, raw, section, kind)
            open_item = {'ma': code, 'parts': [raw], 'at': len(result), 'n': len(emitted), 'con': _MULTILINE_LIMITS[code] if kind == 'gcn' else 1}
            result.extend(emitted)
            return code in ('dc_tt', 'dc', 'dc_thua', 'gc') and not _tidy(raw)
        return False

    for text in lines:
        text = unicodedata.normalize('NFC', text).strip()
        if not text:
            continue
        folded = fold_upper(text)
        new_section = next((name for name, pattern in _SECTIONS if pattern.search(folded)), None)
        if new_section and kind == 'gcn':
            finish_change()
            section, pending, open_item, table_header = new_section, [], None, None
            continue
        if section == 'het':
            continue
        if kind == 'gcn' and re.match(r'^VAO SO CAP GIAY CHUNG NHAN\D*$', folded):
            wait_serial, open_item, pending = 3, None, []
            continue
        if wait_serial:
            wait_serial -= 1
            match = re.match(r'^SO\W*(\d{3,6})(?!\d)', re.sub(r'(?<=\d)\.(?=\d)', '', folded))
            if match:
                wait_serial = 0
                add_item('E', None, match.group(1))
                continue
        address_continuation = bool(open_item and open_item['ma'] in _ADDRESS_CODES and open_item['con'] > 0 and _ADMIN_UNIT_RE.match(folded) and len(folded) < 40)
        if not address_continuation and (_SKIP_RE.search(folded) or _HEADING_RE.search(folded) or (len(folded) <= 40 and ':' not in folded and _MAP_LABEL_RE.search(folded))):
            if not _MAP_LABEL_RE.search(folded):
                finish_change()
            open_item, pending = None, []
            continue
        if _SIGNER_RE.search(folded) and len(folded) < 70 and not re.search(r'\d{3}', folded):
            after_signer, open_item, pending = 2, None, []
            continue
        if after_signer:
            after_signer -= 1
            if _is_name(_tidy(text)):
                continue                                      # tên người ký
            after_signer = 0
        match = _SERIAL_RE.match(folded) if kind == 'gcn' else None
        if match:
            open_item, pending = None, []
            add_item('C', None, match.group(1) + ' ' + match.group(2))
            continue
        if section == 'bd' and not labels_only:
            issued = [item for item in _line_labels(text, folded) if item[2] in ('vs', 'ph')]
            if issued:                                           # dòng cấp giấy lạc vào phần này (OCR đọc lệch thứ tự)
                for start, end, code in issued:
                    handle_label(code, text[end:], folded[end:])
                continue
            match = _CHANGE_DATE_RE.match(folded)
            if match:
                result.append(['o', '', 'Ngày', '%02d/%02d/%s' % (int(match.group(1)), int(match.group(2)), match.group(3)), 0])
                continue
            cells = [cell.strip() for cell in text.split('|')]
            has_date = len(cells) >= 3 and bool(_DATE_CELL_RE.match(_tidy(cells[0])))
            content = cells[1] if has_date else cells[0]
            cleaned = _tidy(content)
            if not cleaned or _DATE_CELL_RE.match(cleaned):
                continue                                      # dòng chỉ có ô bên phải (ngày xác nhận, chữ ký)
            if has_date or _CHANGE_START_RE.search(fold_upper(cleaned)):
                finish_change()
                change_parts = [content]
            elif change_parts is not None:
                change_parts.append(content)
            elif len(cleaned) >= 25 and len(cleaned.split()) >= 5:
                change_parts = [content]
            continue
        if '|' in text and kind == 'gcn' and section != 'bd':
            folded_cells = [fold_upper(cell) for cell in text.strip().split('|')]
            if sum(1 for cell in folded_cells if re.search(r'TO BAN DO|SO TO|THUA|DIEN TICH|MUC DICH|THOI HAN', cell)) >= 3:
                table_header = [next(((column, name) for column, name, pattern in _TABLE_COLUMNS if re.search(pattern, cell)), ('', '')) for cell in folded_cells]
                section, open_item, pending = 'thua', None, []
                continue
        entries = _line_labels(text, folded)
        if kind != 'gcn' and not entries and re.match(r'^SO\s*:?\s*\d{9,12}\b', folded):
            entries = [(0, 2, 'id')]
        if not entries:
            if pending:                                           # giá trị của nhãn ở dòng trên
                for code in pending:
                    handle_label(code, text, folded)
                pending = []
                continue
            if open_item and open_item['con'] > 0 and re.search(r'[^\W\d_]{2}', text) and not ('|' in text and kind == 'gcn' and section != 'bd') \
                    and not re.match(r'^\(?[a-zđ\d]{1,2}[).]\s', text) and not _DATE_CELL_RE.match(text) \
                    and not (open_item['ma'] in ('dc_tt', 'dc', 'dc_thua', 'tai') and kind == 'gcn'
                             and re.search(r'TINH [A-Z]+ [A-Z]+\W*$|THANH PHO [A-Z]+ [A-Z]+\W*$', fold_upper(' '.join(open_item['parts'])))):
                open_item['con'] -= 1
                last_part = open_item['parts'][-1].rstrip()
                joiner = ', ' if _tidy(last_part) and not last_part.endswith((',', '-', '–')) and (kind != 'gcn' or (open_item['ma'] in _ADDRESS_CODES and _ADMIN_UNIT_RE.match(folded))) else ' '
                open_item['parts'].append(joiner + text)
                new_items = _emit(open_item['ma'], ''.join(open_item['parts']), section, kind)
                result[open_item['at']:open_item['at'] + open_item['n']] = new_items
                open_item['n'] = len(new_items)
                continue
            kept_open, open_item = open_item, None
            if labels_only:
                continue
            if '|' in text and section == 'thua':
                cells = [cell.strip() for cell in text.strip().split('|')]
                row_cells = []
                for index, cell in enumerate(cells):
                    cell = _tidy(cell)
                    if not cell or cell in ('-', '–', '—'):
                        continue
                    column, name = table_header[index] if table_header and index < len(table_header) and abs(len(table_header) - len(cells)) <= 1 else ('', '')
                    if column == 'AA':
                        cell = _number_text(cell) or cell
                    row_cells.append([(column + ' · ' + name) if column else name, cell])
                if row_cells:
                    result.append(['b', row_cells])
                continue
            if section in ('sodo', 'the'):
                continue
            value = _tidy(text)
            if after_person and section == 'nguoi' and len(value) >= 8 and (_ADDRESS_START_RE.match(folded) or value.count(',') >= 2) and not re.search(r'\d{4}', value):
                after_person = False
                add_item('L', None, value)
                open_item = {'ma': 'dc_tt', 'parts': [text], 'at': len(result) - 1, 'n': 1, 'con': 1}
                continue
            after_person = False
            if len(value) < 12 or len(value.split()) < 3 or not re.search(r'[^\W\d_]{2,}\s+[^\W\d_]{2,}', value) or _is_name(value) \
                    or re.fullmatch(r'[Il1|\s\d.,\-]+', value):
                open_item = kept_open                                   # số đo trên sơ đồ, mã lưu trữ, chữ rời (trang đọc hỏng), tên người ký: bỏ qua
                continue
            result.append(['k', '', value])
            continue
        # ---- dòng có nhãn
        open_item, pending, open_index = None, [], -1
        after_person = any(item[2] in ('ten', 'ten2', 'sinh', 'id') for item in entries) and not any(item[2] in _ADDRESS_CODES for item in entries)
        if section == 'nguoi' and any(item[2] in ('thua', 'to', 'md', 'ng', 'th', 'dt', 'dc_thua') for item in entries):
            section = 'thua'
        for index, (start, end, code) in enumerate(entries):
            next_start = entries[index + 1][0] if index + 1 < len(entries) else len(text)
            if code == 'ngay':
                if section != 'bd' and kind == 'gcn':
                    digits = re.findall(r'\d+', folded[start:end])
                    add_item('D', None, '%02d/%02d/%s' % (int(digits[0]), int(digits[1]), digits[2]))
                continue
            if code == 'dc' and re.match(r'^\W*(?:[A-ZD]\s*[).]|\d+\s*[.)]|[-+])\s*$', folded[:start] or 'x'):
                code = 'dc_thua'                                # "b) Địa chỉ:", "e. Địa chỉ:", "- Địa chỉ:" = địa chỉ thửa đất
            if code == 'bo' and folded[start:end].lstrip().startswith('TAI') and start == 0 and section != 'the':
                code = 'tai'                                    # "Tại: Thôn Triệu - Xã Đan Hội" (giấy mẫu cũ) = nơi có đất
            before = open_item
            if handle_label(code, text[end:next_start], folded[end:next_start]):
                pending.append(code)
            if open_item is not before:
                open_index = index
        if open_item is not None and open_index != len(entries) - 1:
            open_item = None
    finish_change()
    return result


@loi_rust.choose('loc_thong_tin')
def filter_info(text, focus=None, kind='gcn'):
    """Xem mô tả đầu file."""
    result = []
    try:
        result = _parse((text or '').split('\n'), kind, False)
    except Exception:  # noqa: BLE001
        pass
    try:
        if focus and kind == 'gcn':
            seen = {(item[1], item[3]) for item in result if item[0] == 'o'}
            extra = [item for item in _parse(str(focus).split('\n'), kind, True) if item[0] == 'o' and item[1] in ('C', 'D', 'E')
                    and (item[1], item[3]) not in seen]
            for item in extra:
                item[4] = 1
            result = extra + result
    except Exception:  # noqa: BLE001
        pass
    issue_dates = {item[3] for item in result if item[0] == 'o' and item[1] == 'D'}
    result = [item for item in result if not (item[0] == 'o' and item[1] == '' and item[2] == 'Ngày' and item[3] in issue_dates)]
    deduped, seen = [], set()
    for item in result:                                              # bỏ mục lặp y hệt trong cùng trang (mục của câu biến động tính riêng)
        key = (item[0], item[1], item[3], item[4] == 2) if item[0] == 'o' else (item[0], str(item[1:]))
        if key in seen:
            continue
        seen.add(key)
        deduped.append(item)
    return deduped
