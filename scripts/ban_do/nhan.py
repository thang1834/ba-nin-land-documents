"""
Nhãn chữ trên bản đồ: chuyển mã TCVN3 (font ABC .VnTime…) sang Unicode và phân loại nội dung một dòng nhãn.

Bản đồ gCadas/Famis ghi chữ bằng font TCVN3: MicroStation trả về chuỗi cp1252 kiểu "NguyÔn V¨n Dòng" (= Nguyễn Văn Dũng).
Một số tờ đã có chữ Unicode sẵn → chỉ chuyển khi chuỗi chứa ký tự TCVN3 và không có ký tự ngoài Latin-1.
"""

import re

# Bảng TCVN3 → Unicode (mã 0xA1–0xFE của bảng ABC; chữ hoa có dấu dùng chung glyph chữ thường trong font .VnTimeH)
_TCVN3 = {
    '¡': 'Ă', '¢': 'Â', '£': 'Ê', '¤': 'Ô', '¥': 'Ơ', '¦': 'Ư', '§': 'Đ',
    '¨': 'ă', '©': 'â', 'ª': 'ê', '«': 'ô', '¬': 'ơ', '\xad': 'ư', '®': 'đ',
    'µ': 'à', '¶': 'ả', '·': 'ã', '¸': 'á', '¹': 'ạ',
    '»': 'ằ', '¼': 'ẳ', '½': 'ẵ', '¾': 'ắ', 'Æ': 'ặ',
    'Ç': 'ầ', 'È': 'ẩ', 'É': 'ẫ', 'Ê': 'ấ', 'Ë': 'ậ',
    'Ì': 'è', 'Î': 'ẻ', 'Ï': 'ẽ', 'Ð': 'é', 'Ñ': 'ẹ',
    'Ò': 'ề', 'Ó': 'ể', 'Ô': 'ễ', 'Õ': 'ế', 'Ö': 'ệ',
    '×': 'ì', 'Ø': 'ỉ', 'Ü': 'ĩ', 'Ý': 'í', 'Þ': 'ị',
    'ß': 'ò', 'á': 'ỏ', 'â': 'õ', 'ã': 'ó', 'ä': 'ọ',
    'å': 'ồ', 'æ': 'ổ', 'ç': 'ỗ', 'è': 'ố', 'é': 'ộ',
    'ê': 'ờ', 'ë': 'ở', 'ì': 'ỡ', 'í': 'ớ', 'î': 'ợ',
    'ï': 'ù', 'ñ': 'ủ', 'ò': 'ũ', 'ó': 'ú', 'ô': 'ụ',
    'õ': 'ừ', 'ö': 'ử', '÷': 'ữ', 'ø': 'ứ', 'ù': 'ự',
    'ú': 'ỳ', 'û': 'ỷ', 'ü': 'ỹ', 'ý': 'ý', 'þ': 'ỵ',
}
_BANG = str.maketrans(_TCVN3)
# Ký tự Latin-1 vừa là chữ Việt Unicode hợp lệ (à á â ã è é ê ì í ò ó ô õ ù ú ý và chữ hoa) vừa là mã TCVN3 → không đủ
# để kết luận; chỉ chuyển khi có ít nhất một ký tự chỉ TCVN3 mới dùng.
_CHI_TCVN3 = {c for c in _TCVN3 if c not in 'àáâãèéêìíòóôõùúýÀÁÂÃÈÉÊÌÍÒÓÔÕÙÚÝ'}


def bang_ma(s):
    """'unicode' (có ký tự > U+00FF) / 'tcvn3' (có ký tự chỉ TCVN3) / None (chỉ ASCII hoặc chữ Latin-1 mập mờ như 'xã')."""
    if not s:
        return None
    if any(ord(c) > 0xFF for c in s):
        return 'unicode'
    if any(c in _CHI_TCVN3 for c in s):
        return 'tcvn3'
    return None


def tcvn3_sang_unicode(s, mac_dinh=None):
    """Chuyển nếu chuỗi là TCVN3; chuỗi mập mờ (chỉ dấu Latin-1 như 'Phè'/'xã') theo mac_dinh ('tcvn3' thì chuyển)."""
    ma = bang_ma(s) or mac_dinh
    return s.translate(_BANG) if ma == 'tcvn3' else s


def giai_ma_texts(texts):
    """
    texts: [{'level', 'lines', ...}] đọc từ DGN → bản sao với lines đã Unicode.
    Chuỗi mập mờ giải theo đa số của nhóm cùng (level, text node hay text rời); nhóm không có mẫu chắc chắn thì theo cả tờ;
    cả tờ không có mẫu thì giữ nguyên. Cùng một tờ có thể trộn hai bảng mã (nhãn gCadas Unicode, chữ cũ TCVN3).
    """
    from collections import Counter
    dem = {}
    tong = Counter()
    for t in texts:
        k = (t.get('level'), len(t['lines']) > 1)
        for ln in t['lines']:
            ma = bang_ma(ln or '')
            if ma:
                dem.setdefault(k, Counter())[ma] += 1
                tong[ma] += 1
    mac_dinh_to = tong.most_common(1)[0][0] if tong else None
    out = []
    for t in texts:
        k = (t.get('level'), len(t['lines']) > 1)
        md = dem[k].most_common(1)[0][0] if k in dem else mac_dinh_to
        out.append({**t, 'lines': [tcvn3_sang_unicode(ln or '', md) for ln in t['lines']]})
    return out


_SO_NGUYEN = re.compile(r'^\d{1,5}$')
_SO_THAP_PHAN = re.compile(r'^\d{1,7}[.,]\d{1,2}$')
_MA_DAT = re.compile(r'^[A-Z]{2,4}(\+[A-Z]{2,4})*$')


def phan_loai(dong, ma_loai_dat):
    """
    Một dòng nhãn (đã Unicode, đã strip) → (loại, giá trị):
      'so'      số nguyên (ứng viên số thửa / số tờ)      → int
      'dien_tich' số thập phân (m²)                        → float
      'loai_dat' mã loại đất, có thể ghép "ODT+CLN"         → str
      'ten'     chữ có chữ cái (tên chủ, địa danh, ghi chú) → str
      None      rỗng / ký hiệu lẻ ('/', '(9.7 m2)'…)
    ma_loai_dat: tập mã hợp lệ (ONT, LUC…); mã lạ dạng chữ hoa vẫn nhận là loai_dat nếu mọi phần đều có trong tập.
    """
    s = dong.strip()
    if not s:
        return None, None
    if _SO_NGUYEN.match(s):
        return 'so', int(s)
    if _SO_THAP_PHAN.match(s):
        return 'dien_tich', float(s.replace(',', '.'))
    if _MA_DAT.match(s) and all(p in ma_loai_dat for p in s.split('+')):
        return 'loai_dat', s
    if re.search(r'[^\W\d_]', s) and len(s) > 1:
        return 'ten', s
    return None, None


def ma_loai_dat_tu_json(data):
    """Gom mọi mã 3 chữ cái ở nhánh 'A' (LOẠI ĐẤT) của land-classification-codes.json → set."""
    out = set()

    def di(node):
        if isinstance(node, dict):
            code = node.get('code')
            if isinstance(code, str) and len(code) == 3 and code.isupper():
                out.add(code)
            for v in node.values():
                di(v)
        elif isinstance(node, list):
            for v in node:
                di(v)

    goc = data.get('landClassificationCodes', data) if isinstance(data, dict) else data
    di(goc.get('A', goc) if isinstance(goc, dict) else goc)
    return out


def tach_dong(lines):
    """Các dòng (đã Unicode) của một text/text node → danh sách dòng con (tách thêm theo '/' kiểu '12/263.9')."""
    out = []
    for ln in lines:
        for part in (ln or '').split('/'):
            part = part.strip()
            if part:
                out.append(part)
    return out
