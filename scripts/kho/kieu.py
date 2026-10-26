"""
Kiểu dữ liệu ô Google Sheets cho lớp bảng (kho/bang.py), theo kiểm thử độ trung thực 26/10/2026 (kho_thu_sheets.py):

- Ghi dữ liệu luôn RAW với giá trị có kiểu, không USER_ENTERED, không thêm dấu nháy: chuỗi cho CCCD / mã / số phát hành trên
  cột định dạng TEXT (người gõ trên web vào cột TEXT cũng giữ số 0 đầu — F-04), **số serial** cho ngày (RAW chuỗi "06/10/2003"
  thành chữ), số cho số. Cột chuỗi đều định dạng TEXT nên Sheets không tự đổi "1/2" thành ngày khi người gõ.
- Đọc UNFORMATTED_VALUE + SERIAL_NUMBER: ngày về date, số nguyên về int, số trong cột chuỗi về chuỗi không ".0".
- Công thức gửi qua API theo locale của bảng: vi_VN dùng ';' giữa đối số và ',' thập phân (F-08) → viết mẫu kiểu Excel
  (',' và '.') rồi đổi bằng cong_thuc(); mẫu dùng {Tên cột} và {r} (số dòng) để không phụ thuộc vị trí cột.
"""

import math
import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime, timedelta

CHUOI, NGAY, SO, CONG_THUC = 'chuoi', 'ngay', 'so', 'cong_thuc'
MAY, NGUOI = 'may', 'nguoi'
NGAY_GOC = date(1899, 12, 30)                 # số serial 0 của Sheets / Excel
MAU_NGAY = 'dd/mm/yyyy'
LOCALE_CHAM_PHAY = {'vi_VN'}                  # locale đã kiểm dùng ';' và ',' thập phân trong công thức
_NGAY_VN = re.compile(r'^\s*(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})\s*$')
_NGAY_ISO = re.compile(r'^\s*(\d{4})-(\d{2})-(\d{2})(?:[ T]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?)?\s*$')


@dataclass(frozen=True)
class Cot:
    """Một cột của bảng. chu: MAY = máy ghi (người sửa trên web chỉ bị cảnh báo), NGUOI = người nhập (máy chỉ ghi ở dòng mới
    hoặc khi có giá trị kỳ vọng). ds: danh sách chọn (dropdown). mau_so: định dạng số, ví dụ '0.0'. cong_thuc: mẫu kiểu Excel
    cho cột CONG_THUC, ví dụ '=IF({Xác minh chủ}="Đã xác minh",…)'."""
    ten: str
    kieu: str = CHUOI
    chu: str = MAY
    ds: tuple = ()
    an: bool = False
    mau_so: str | None = None
    cong_thuc: str | None = None

    def __post_init__(self):
        if self.kieu not in (CHUOI, NGAY, SO, CONG_THUC):
            raise ValueError(f'Cột "{self.ten}": kiểu không hợp lệ {self.kieu!r}')
        if self.chu not in (MAY, NGUOI):
            raise ValueError(f'Cột "{self.ten}": chủ không hợp lệ {self.chu!r}')
        if (self.kieu == CONG_THUC) != bool(self.cong_thuc):
            raise ValueError(f'Cột "{self.ten}": cột công thức phải có mẫu công thức và ngược lại')


def ten_cot(s):
    """Tiêu đề cột so khớp: NFC, bỏ khoảng trắng đầu/cuối."""
    return unicodedata.normalize('NFC', str(s or '')).strip()


def _rong(v):
    return v is None or (isinstance(v, float) and math.isnan(v)) or (isinstance(v, str) and not v.strip())


def chuoi(v):
    """Giá trị → chuỗi NFC đã strip; số nguyên (kể cả 12.0) không có '.0'; rỗng / NaN → ''."""
    if _rong(v):
        return ''
    if isinstance(v, bool):
        return 'TRUE' if v else 'FALSE'
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    if isinstance(v, datetime):
        return v.strftime('%d/%m/%Y') if (v.hour, v.minute, v.second) == (0, 0, 0) else v.strftime('%d/%m/%Y %H:%M:%S')
    if isinstance(v, date):
        return v.strftime('%d/%m/%Y')
    return unicodedata.normalize('NFC', str(v)).strip()


def serial(d):
    """date (và datetime 00:00) → số ngày từ 1899-12-30 (int); datetime có giờ → số thực."""
    if isinstance(d, datetime):
        if (d.hour, d.minute, d.second, d.microsecond) == (0, 0, 0, 0):
            return (d.date() - NGAY_GOC).days
        return (d - datetime(1899, 12, 30)).total_seconds() / 86400
    return (d - NGAY_GOC).days


def tu_serial(x):
    """Số serial → date (nguyên) hoặc datetime (có phần giờ)."""
    if float(x).is_integer():
        return NGAY_GOC + timedelta(days=int(x))
    return datetime(1899, 12, 30) + timedelta(days=float(x))


def doc_ngay(v):
    """'06/10/2003', '6-10-2003', '2003-10-06', '2003-10-06 00:00:00', date, datetime → date; không đọc được → None."""
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    s = str(v or '')
    try:
        m = _NGAY_VN.match(s)
        if m:
            return date(int(m[3]), int(m[2]), int(m[1]))
        m = _NGAY_ISO.match(s)
        if m:
            return date(int(m[1]), int(m[2]), int(m[3]))
    except ValueError:
        return None
    return None


def _so(v):
    """Số hoặc chuỗi số ('86,3', '86.3', '1.234,5' không nhận) → int / float; không phải số → None."""
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        if isinstance(v, float) and math.isnan(v):
            return None
        return int(v) if float(v).is_integer() else float(v)
    s = str(v).strip().replace(' ', '').replace(' ', '')
    if s.count(',') == 1 and '.' not in s:
        s = s.replace(',', '.')
    try:
        x = float(s)
    except ValueError:
        return None
    return int(x) if x.is_integer() else x


def gia_tri_ghi(v, cot):
    """Giá trị gửi RAW cho cột (None = ô trống / bỏ qua). Không đọc được theo kiểu cột thì giữ nguyên dạng chuỗi — không mất dữ liệu."""
    if cot.kieu == CONG_THUC or _rong(v):
        return None
    if cot.kieu == NGAY:
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            return v                                            # đã là số serial
        if isinstance(v, (date, datetime)):
            return serial(v)
        d = doc_ngay(v)
        return serial(d) if d else chuoi(v)
    if cot.kieu == SO:
        x = _so(v)
        return x if x is not None else chuoi(v)
    return chuoi(v)


def o_ghi(v, cot):
    """userEnteredValue cho updateCells; None = xóa ô."""
    x = gia_tri_ghi(v, cot)
    if x is None:
        return None
    return {'stringValue': x} if isinstance(x, str) else {'numberValue': x}


def gia_tri_doc(v, cot, ngay='date'):
    """Giá trị đọc UNFORMATTED_VALUE + SERIAL_NUMBER → Python. Ô trống: '' cho cột chuỗi / công thức, None cho ngày / số.
    ngay='chuoi' trả ngày dạng 'dd/mm/yyyy'."""
    if cot.kieu in (CHUOI, CONG_THUC):
        return chuoi(v)
    if _rong(v):
        return None
    if cot.kieu == NGAY:
        d = tu_serial(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else doc_ngay(v)
        if d is None:
            return chuoi(v)                                     # chữ người gõ không phải ngày: trả nguyên
        return chuoi(d) if ngay == 'chuoi' else d
    x = _so(v)
    return x if x is not None else chuoi(v)


def bang_nhau(a, b, cot):
    """Hai giá trị cùng nghĩa trong cột (so theo dạng sẽ ghi): '012' ≠ 12, '86,3' = 86.3, date = serial."""
    return gia_tri_ghi(a, cot) == gia_tri_ghi(b, cot)


def dinh_dang(cot):
    """numberFormat của cột (None = để mặc định)."""
    if cot.kieu == CHUOI:
        return {'type': 'TEXT'}
    if cot.kieu == NGAY:
        return {'type': 'DATE', 'pattern': MAU_NGAY}
    if cot.kieu == SO and cot.mau_so:
        return {'type': 'NUMBER', 'pattern': cot.mau_so}
    return None


def cong_thuc(f, locale='vi_VN'):
    """Công thức kiểu Excel (',' giữa đối số, '.' thập phân) → dạng locale của bảng (None: giữ dạng Excel, cho file xlsx).
    Không đổi chữ trong "…" và tên tab '…'."""
    if locale not in LOCALE_CHAM_PHAY:
        return f
    out, trong, n = [], None, len(f)
    for i, ch in enumerate(f):
        if trong:
            if ch == trong:
                trong = None
        elif ch in '"\'':
            trong = ch
        elif ch == ',':
            ch = ';'
        elif ch == '.' and 0 < i < n - 1 and f[i - 1].isdigit() and f[i + 1].isdigit():
            ch = ','
        out.append(ch)
    return ''.join(out)


def cong_thuc_dong(mau, r, chu_cot, locale='vi_VN'):
    """Mẫu công thức → công thức của dòng r: {r} = số dòng, {Tên cột} = chữ cột + r (chu_cot: tên → chữ cột). Không dùng mảng {…}."""
    def thay(m):
        ten = m[1]
        if ten == 'r':
            return str(r)
        if ten not in chu_cot:
            raise KeyError(f'Mẫu công thức nhắc tới cột không có trong bảng: {ten!r}')
        return f'{chu_cot[ten]}{r}'
    return cong_thuc(re.sub(r'\{([^{}]+)\}', thay, mau), locale)


def chu_cot(i):
    """Chỉ số cột 0-based → chữ cột (0 → A, 26 → AA)."""
    s, i = '', i + 1
    while i:
        i, d = divmod(i - 1, 26)
        s = chr(65 + d) + s
    return s


def so_cot(chu):
    """Chữ cột → chỉ số 0-based."""
    n = 0
    for ch in chu.upper():
        n = n * 26 + ord(ch) - 64
    return n - 1
