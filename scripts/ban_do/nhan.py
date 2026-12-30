"""
Nhãn chữ trên bản đồ: chuyển mã TCVN3 (font ABC .VnTime…) sang Unicode và phân loại nội dung một dòng nhãn.

Bản đồ gCadas/Famis ghi chữ bằng font TCVN3: MicroStation trả về chuỗi cp1252 kiểu "NguyÔn V¨n Dòng" (= Nguyễn Văn Dũng).
Một số tờ đã có chữ Unicode sẵn → chỉ chuyển khi chuỗi chứa ký tự TCVN3 và không có ký tự ngoài Latin-1.
Chữ chuyển mã hai lần (bộ Vũ Xá, Đan Hội-Ở của Cẩm Lý, 04/11/2026: "ï»¿ThÂ«n VÌ£ TrÃ¯" = "Thôn Vũ Trù") gỡ trước bằng go_ma_kep.
"""

import re

import loi_rust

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
_TABLE = str.maketrans(_TCVN3)
# Ký tự Latin-1 vừa là chữ Việt Unicode hợp lệ (à á â ã è é ê ì í ò ó ô õ ù ú ý và chữ hoa) vừa là mã TCVN3 → không đủ
# để kết luận; chỉ chuyển khi có ít nhất một ký tự chỉ TCVN3 mới dùng.
_TCVN3_ONLY = {c for c in _TCVN3 if c not in 'àáâãèéêìíòóôõùúýÀÁÂÃÈÉÊÌÍÒÓÔÕÙÚÝ'}


@loi_rust.choose('bang_ma')
def encoding_name(s):
    """'unicode' (có ký tự > U+00FF) / 'tcvn3' (có ký tự chỉ TCVN3) / None (chỉ ASCII hoặc chữ Latin-1 mập mờ như 'xã')."""
    if not s:
        return None
    if any(ord(c) > 0xFF for c in s):
        return 'unicode'
    if any(c in _TCVN3_ONLY for c in s):
        return 'tcvn3'
    return None


def _cp1252_byte(s):
    """Chuỗi MicroStation / ezdxf trả (đọc DXF theo cp1252) → byte gốc; ký tự U+0080–U+00FF không có trong cp1252 (0x81, 0x8D, 0x8F,
    0x90, 0x9D) là chính byte đó. Ký tự ngoài → None (chuỗi Unicode thật)."""
    b = bytearray()
    for c in s:
        try:
            b += c.encode('cp1252')
        except UnicodeEncodeError:
            if ord(c) > 0xFF:
                return None
            b.append(ord(c))
    return bytes(b)


def _cp1252_char(b):
    """Byte → chuỗi như MicroStation trả (cp1252; byte cp1252 không có giữ nguyên mã)."""
    return ''.join(bytes([x]).decode('cp1252', errors='ignore') or chr(x) for x in b)


@loi_rust.choose('go_ma_kep')
def unwrap_double_encoding(s):
    """Gỡ chữ bị chuyển mã hai lần: chữ TCVN3 bị một công cụ đọc nhầm theo bảng Windows-1258 rồi lưu UTF-8 (thường kèm BOM) vào .dgn,
    MicroStation lại trả theo cp1252 → "ï»¿ThÂ«n VÌ£ TrÃ¯ TrÂ¹i". Ngược lại từng lớp: byte cp1252 → giải UTF-8 → bỏ BOM → mã lại
    Windows-1258 = byte TCVN3 → chuỗi cp1252 như chữ TCVN3 thường ("Th«n Vò Trï Tr¹i"), để tcvn3_sang_unicode làm nốt. Kết quả UTF-8
    là Unicode thật (có chữ ngoài Windows-1258, ví dụ "ễ") thì trả luôn. Chuỗi không giải được UTF-8 (TCVN3 / Unicode thường — mọi
    dòng của bộ Cẩm Lý, Đan Hội-NN) giữ nguyên. Ký tự riêng U+E001 MicroStation trả thay một byte không ánh xạ được: theo các tờ đã
    gặp "Â" + U+E001 là "ẩ" (Cẩm, phẩm, Cẩn), "Ã" + U+E001 là "ủ" (của, Thủy, Sủng); U+E000 chưa rõ, giữ nguyên."""
    if not s or s.isascii():
        return s
    b = _cp1252_byte(s.replace('Â\ue001', 'Ãˆ').replace('Ã\ue001', 'Ã±'))
    if b is None:
        return s
    try:
        u = b.decode('utf-8').lstrip('﻿')
    except UnicodeDecodeError:
        return s
    t3 = bytearray()
    for c in u:
        try:
            t3 += c.encode('cp1258')
        except UnicodeEncodeError:
            if ord(c) > 0xFF:
                return u
            t3.append(ord(c))
    return _cp1252_char(t3)


_AFTER_LETTER = re.compile(r'(?<=[A-Za-z\xa1-\xfe])[~∅]')             # sau chữ cái hoặc ký tự TCVN3 ("§∅nh" = Đỉnh)


def repair_replacement_chars(s):
    """MicroStation trả ký tự khác thay cho vài byte TCVN3 (04/11/2026, mọi bộ của Cẩm Lý): "∅" (ký hiệu đường kính) thay "Ø" = ỉ
    ("t∅nh Bắc Ninh", "T∅ lệ", "ch∅nh lý" — "Ø" thường gần như không còn; sổ Cẩm Lý: Nguyễn Hữu Sỉnh 72 / Sính 12, Vũ Trí Chỉnh
    100 / Chính 4), "~" thay "Þ" = ị ("Đơn v~", "Phạm Th~"). Chỉ đổi khi ký tự đứng ngay sau chữ cái / ký tự TCVN3 và chuỗi là 8-bit
    (không có chữ ngoài Latin-1 trừ "∅") — "∅", "~" đứng riêng (ký hiệu thật) giữ nguyên. Chuỗi Unicode gõ "Ð" (Eth) thay "Đ" ("Ðào", "Ðường") → "Đ"."""
    if not s or s.isascii() and '~' not in s:
        return s
    if any(ord(c) > 0xFF and c != '∅' for c in s):
        return s.replace('Ð', 'Đ').replace('ð', 'đ')
    return _AFTER_LETTER.sub(lambda m: 'Ø' if m.group() == '∅' else 'Þ', s)


@loi_rust.choose('tcvn3_sang_unicode')
def tcvn3_to_unicode(s, default=None):
    """Chuyển nếu chuỗi là TCVN3; chuỗi mập mờ (chỉ dấu Latin-1 như 'Phè'/'xã') theo mac_dinh ('tcvn3' thì chuyển)."""
    code = encoding_name(s) or default
    return s.translate(_TABLE) if code == 'tcvn3' else s


@loi_rust.choose('giai_ma_texts')
def decode_texts(texts):
    """
    texts: [{'level', 'lines', ...}] đọc từ DGN → bản sao với lines đã Unicode.
    Chuỗi mập mờ giải theo đa số của nhóm cùng (level, text node hay text rời); nhóm không có mẫu chắc chắn thì theo cả tờ;
    cả tờ không có mẫu thì giữ nguyên. Cùng một tờ có thể trộn hai bảng mã (nhãn gCadas Unicode, chữ cũ TCVN3).
    """
    from collections import Counter
    texts = [{**t, 'lines': [repair_replacement_chars(unwrap_double_encoding(ln or '')) for ln in t['lines']]} for t in texts]
    count = {}
    total = Counter()
    for t in texts:
        k = (t.get('level'), len(t['lines']) > 1)
        for ln in t['lines']:
            code = encoding_name(ln or '')
            if code:
                count.setdefault(k, Counter())[code] += 1
                total[code] += 1
    default_code = total.most_common(1)[0][0] if total else None
    out = []
    for t in texts:
        k = (t.get('level'), len(t['lines']) > 1)
        md = count[k].most_common(1)[0][0] if k in count else default_code
        out.append({**t, 'lines': [tcvn3_to_unicode(ln or '', md) for ln in t['lines']]})
    return out


_INTEGER = re.compile(r'^\d{1,5}$')
_DECIMAL = re.compile(r'^\d{1,7}[.,]\d{1,2}$')
_LAND_CODE = re.compile(r'^[A-Z]{2,4}(\+[A-Z]{2,4})*$')


def classify(line, land_type_code):
    """
    Một dòng nhãn (đã Unicode, đã strip) → (loại, giá trị):
      'so'      số nguyên (ứng viên số thửa / số tờ)      → int
      'dien_tich' số thập phân (m²)                        → float
      'loai_dat' mã loại đất, có thể ghép "ODT+CLN"         → str
      'ten'     chữ có chữ cái (tên chủ, địa danh, ghi chú) → str
      None      rỗng / ký hiệu lẻ ('/', '(9.7 m2)'…)
    ma_loai_dat: tập mã hợp lệ (ONT, LUC…); mã lạ dạng chữ hoa vẫn nhận là loai_dat nếu mọi phần đều có trong tập.
    """
    s = line.strip()
    if not s:
        return None, None
    if _INTEGER.match(s):
        return 'so', int(s)
    if _DECIMAL.match(s):
        return 'dien_tich', float(s.replace(',', '.'))
    if _LAND_CODE.match(s) and all(p in land_type_code for p in s.split('+')):
        return 'loai_dat', s
    if re.search(r'[^\W\d_]', s) and len(s) > 1:
        return 'ten', s
    return None, None


def land_type_codes_from_json(data):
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

    corner = data.get('landClassificationCodes', data) if isinstance(data, dict) else data
    di(corner.get('A', corner) if isinstance(corner, dict) else corner)
    return out


def split_lines(lines):
    """Các dòng (đã Unicode) của một text/text node → danh sách dòng con (tách thêm theo '/' kiểu '12/263.9')."""
    out = []
    for ln in lines:
        for part in (ln or '').split('/'):
            part = part.strip()
            if part:
                out.append(part)
    return out
