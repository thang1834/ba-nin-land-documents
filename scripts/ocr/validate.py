"""
Đối chiếu GT ↔ GCN trong từng hồ sơ, dựng dòng người–thửa có căn cứ tài liệu và danh sách vấn đề.

Nguyên tắc (quy định nhập cachnhap.txt, 05/11/2026; người nhận chuyển quyền thành người của dòng — 10/11/2026):
- Mỗi người có tên trên GCN (trang cấp, tên đã đính chính) một dòng; GCN nhiều thửa → số thửa × số người. Trang Những thay đổi có
  chuyển nhượng / tặng cho / thừa kế / phân chia… → người của dòng (H–N) là NGƯỜI NHẬN ở lần chuyển quyền cuối (mỗi người nhận một
  dòng × mỗi thửa), chủ cũ không lập dòng; O/P/Q/R máy không điền. Thẻ GT không khớp người nào của dòng không lập dòng, chỉ ghi chú.
- Không có chuyển quyền và không thẻ GT nào khớp chủ trên GCN (GT là giấy tờ người khác — 14/11/2026) → H–N theo GCN, O/P/Q là người
  trên thẻ (ghép theo thứ tự chủ ↔ thẻ, thẻ thừa chỉ ghi chú).
- Thẻ GT chỉ dùng cho I/J khi cùng người với H; còn lại theo GCN.
- Không tự đồng nhất mã hồ sơ với số phát hành; không lấy ngày biến động làm ngày cấp.
- Đủ C/D/I/J chỉ là tiêu chí đủ trường, không xác nhận nội dung đúng pháp lý.
"""

import re
import unicodedata
from datetime import date, datetime

import loi_rust
from ocr import dia_chi
from ocr.extract import RECIPIENT_ADDRESS_PATTERN, GCN_ID_PATTERN, GCN_BIRTH_DATE_PATTERN, OWNER_RE, BIRTH_YEAR_PATTERN, fold, norm_name, parse_date

# Bộ cột loại đất / diện tích trong báo cáo: chỉ một bên có giá trị → dòng tô vàng cần xem lại (chốt 23/10/2026)
LAND_TYPE_LEVEL = (('Z', 'AA'), ('AE', 'AF'), ('AJ', 'AK'))
# Loại đất i → cột nguồn gốc của nó (cachnhap 05/11/2026: Z → AB, AE → AG, AJ → AL)
ORIGIN_LEVEL = (('Z', 'AB'), ('AE', 'AG'), ('AJ', 'AL'))
# Mã loại đất trong danh sách chọn của mẫu BIEU 01 (TrangThaiXacThucSoGiayTo!A45:A52)
SAMPLE_LAND_TYPE_CODE = ('ONT', 'ODT', 'CLN', 'NTS', 'BHK', 'LUC', 'LUK', 'RSX')
# Nguồn gốc (AB/AG/AL) ghi đúng từng chữ như danh sách chọn (TrangThaiXacThucSoGiayTo!A20:A23): sổ đỏ / sổ hồng × đất ở (có thu tiền)
# / loại khác (không thu tiền). Không nhận ra màu bìa → theo ngày cấp: trước 10/12/2009 là sổ đỏ, từ 10/12/2009 là sổ hồng
PINK_BOOK_DATE = date(2009, 12, 10)
SAMPLE_ORIGIN = {
    ('do', True): 'Công nhận QSDĐ như giao đất có thu tiền sử dụng đất',
    ('do', False): 'Công nhận QSDĐ như giao đất không thu tiền sử dụng đất',
    ('hong', True): 'Nhà nước công nhận quyền sử dụng đất như Nhà nước giao đất có thu tiền sử dụng đất',
    ('hong', False): 'Nhà nước công nhận quyền sử dụng đất như Nhà nước giao đất không thu tiền sử dụng đất',
}
RESIDENTIAL_LAND = ('ONT', 'ODT')
# Mọi giá trị của danh sách chọn Nguồn gốc (A20:A32) — giá trị ngoài danh sách thì Bước 5 tính lại theo NGUON_GOC_MAU
ORIGIN_LIST = (
    'Công nhận QSDĐ như giao đất không thu tiền sử dụng đất', 'Công nhận QSDĐ như giao đất có thu tiền sử dụng đất',
    'Nhà nước công nhận quyền sử dụng đất như Nhà nước giao đất không thu tiền sử dụng đất',
    'Nhà nước công nhận quyền sử dụng đất như Nhà nước giao đất có thu tiền sử dụng đất',
    'Nhà nước giao đất không thu tiền sử dụng đất', 'Nhà nước giao đất có thu tiền sử dụng đất', 'Nhà nước giao đất để quản lý',
    'Nhận chuyển nhượng đất được Công nhận QSDĐ như giao đất có thu tiền sử dụng đất',
    'Nhận chuyển nhượng đất được Công nhận QSDĐ như giao đất không thu tiền sử dụng đất',
    'Được tặng cho đất được Công nhận QSDĐ như giao đất có thu tiền sử dụng đất',
    'Được tặng cho đất được Công nhận QSDĐ như giao đất không thu tiền sử dụng đất',
    'Nhận thừa kế đất được Công nhận QSDĐ như giao đất có thu tiền sử dụng đất',
    'Nhận thừa kế đất được Công nhận QSDĐ như giao đất không thu tiền sử dụng đất',
)

# Biến động chuyển quyền: người nhận ở dòng cuối cùng là chủ sử dụng hiện tại — người của dòng H–N (10/11/2026; từ 05/11 đến 09/11/2026
# ghi ở O/P/Q/R); "thỏa thuận phân chia QSD đất chung của hộ gia đình cho ông …" cũng là chuyển quyền (05/11/2026)
TRANSFER_RE = re.compile(r'tang\s*cho|thua\s*ke|chuyen\s*nhuong|chuyen\s*quyen|nhan\s*chuyen|tai\s*san\s*rieng|phan\s*chia')
# Lý do chuyển quyền (ghi trong ghi chú của dòng) theo từ khóa chuyển quyền cuối cùng của dòng biến động
TRANSFER_REASON = ((r'chuyen\s*nhuong|nhan\s*chuyen', 'Chuyển nhượng'), (r'tang\s*cho', 'Tặng cho'), (r'thua\s*ke', 'Thừa kế'),
                (r'phan\s*chia', 'Phân chia quyền sử dụng đất chung của hộ gia đình'),
                (r'tai\s*san\s*rieng', 'Chuyển thành tài sản riêng'), (r'chuyen\s*quyen', 'Chuyển quyền'))


def _pick(cands, prefer=None):
    """Chọn ứng viên: ưu tiên hàm prefer, sau đó độ tin cậy cao nhất. Trả (ứng viên, ghi chú)."""
    if not cands:
        return None, ''
    pool = [c for c in cands if prefer(c)] if prefer else []
    pool = pool or cands
    best = max(pool, key=lambda c: ((c.get('src') or {}).get('conf') or 0))
    note = ''
    values = {str(c.get('value')) for c in cands if c.get('value')}
    if len(values) > 1:
        note = f'Nhiều giá trị đọc được: {sorted(values)}; chọn {best.get("value")}'
    return best, note


def _issue_date(cert):
    """Ngày cấp: ưu tiên ngày không nằm trong phần biến động và có ngữ cảnh chữ ký/địa danh."""
    cands = [c for c in cert['ngay_cap'] if c.get('value')]
    if not cands:
        return None, 'Không đọc được ngày cấp (dạng ngày…tháng…năm)'
    amend_dates = {b.get('value') for b in cert['bien_dong'] if b.get('value')}
    cands = [c for c in cands if c['value'] not in amend_dates] or cands
    best, note = _pick(cands, prefer=lambda c: ', ngày' in (c.get('ngu_canh') or '') or 'Việt Yên' in (c.get('ngu_canh') or ''))
    return best, note


def _pick_serial(cert, dossier_code):
    cands = [c for c in cert['so_phat_hanh'] if not c.get('cu')]
    old = [c for c in cert['so_phat_hanh'] if c.get('cu')]
    if not cands:
        if old:
            return None, ('Không đọc được số phát hành của giấy này; chỉ thấy số GCN cũ trong ghi chú cấp đổi/tách thửa: '
                          + ', '.join(c['value'] for c in old) + ' — không dùng, xem ảnh để điền C')
        return None, 'Không đọc được số phát hành'
    match = [c for c in cands if c.get('khop_ma_ho_so')]
    if match:
        return match[0], ''
    best, note = _pick(cands)
    return best, (note + '; ' if note else '') + f'Số phát hành đọc được "{best.get("value")}" KHÁC mã hồ sơ "{dossier_code}"'


def _pick_register_number(cert):
    # Số vào sổ in máy có tiền tố chữ ("CH 00002", "H00001"); chuỗi toàn số thường là chữ viết tay đọc sai → không dùng
    cands = [c for c in cert['so_vao_so'] if not c.get('cu') and re.search(r'[A-Z]', str(c.get('value') or ''))]
    doubtful = [c for c in cert['so_vao_so'] if not c.get('cu') and c not in cands]
    old = [c for c in cert['so_vao_so'] if c.get('cu')]
    if not cands and doubtful:
        return None, ('Số vào sổ đọc được "' + ', '.join(c['value'] for c in doubtful)
                      + '" không có tiền tố chữ (có thể viết tay đọc sai) — không dùng, xem ảnh để điền E')
    if not cands:
        if old:
            return None, ('Số vào sổ chỉ đọc được của GCN cũ (ghi chú cấp đổi/tách thửa): ' + ', '.join(c['value'] for c in old)
                          + ' — không dùng; số của giấy này thường viết tay ở trang 2, xem ảnh để điền E')
        return None, 'Không đọc được số vào sổ (thường viết tay/đóng dấu ở trang 2): xem ảnh để điền E'
    return _pick(cands)


@loi_rust.choose('names_close')
def _names_close(a, b):
    """Hai tên chuẩn hóa khác nhau đúng 1 ký tự (Võ/Vũ, Lỹ/Lý sau khi bỏ dấu: cùng chữ) hoặc hơn kém 1 ký tự:
    OCR đọc sai một chữ ở một trong hai giấy, vẫn ghép nhưng ghi chú xem ảnh."""
    a, b = norm_name(a), norm_name(b)
    if not a or not b or a == b or len(a) < 6:
        return False
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b)) == 1
    if abs(len(a) - len(b)) == 1:
        s, l = (a, b) if len(a) < len(b) else (b, a)
        return any(l[:i] + l[i + 1:] == s for i in range(len(l)))
    return False


@loi_rust.choose('ten_cut')
def _truncated_name(a, b):
    """Một tên (từ 2 chữ) là phần đầu của tên kia: máy đọc tên GCN cụt ("Nguyễn Hữu" ↔ thẻ "Nguyễn Hữu Chào" — chữ viết tay không đọc
    được, tên vắt dòng) hoặc thừa chữ. Cha con thường chung họ và đệm nên KHÔNG ghép thẻ theo dấu hiệu này — chỉ để không coi thẻ là
    người khác (O/P/Q) và ghi chú cho người kiểm."""
    x, y = norm_name(a).split(), norm_name(b).split()
    return len(x) >= 2 and len(y) >= 2 and x != y and (x[:len(y)] == y or y[:len(x)] == x)


def _current_owner_names(cert):
    """Tên người nhận ở dòng biến động chuyển quyền cuối cùng (tặng cho/thừa kế/chuyển nhượng); rỗng nếu không có."""
    for ev in reversed(cert.get('bien_dong', [])):
        if ev.get('ten') and TRANSFER_RE.search(fold(ev.get('noi_dung', ''))):
            return {norm_name(n) for n in (ev.get('ten_cuoi') or ev['ten'])}
    return set()


@loi_rust.choose('la_cccd')
def is_cccd(v):
    """Số CCCD / định danh 12 chữ số."""
    return bool(re.fullmatch(r'\d{12}', str(v or '').strip()))


# Ô I của người đã chết (22/11/2026, người dùng: "cột I … cho phép điền cccd hoặc select Chết"): chữ ghi thay số định danh, vào báo cáo
# như đã ghi; I đã có giá trị nên dòng không thiếu I, BC / BD / BE để trống (không phải CCCD 12 số)
DEAD_I = 'Chết'

# Nhãn lỗi chuẩn (skill OCR Việt Yên, 16/12/2026): gắn kèm issue tự do ở '_nhan_loi' để thống kê/lọc
ERROR_LABEL = ('THIEU_GIAY_TO_DONG_CHU', 'THUA_KE_CAN_XAC_MINH', 'CHUYEN_NHUONG_MOT_PHAN', 'MA_KHONG_KHOP', 'CHENH_THUA', 'THIEU_GT')
_ERROR_LABEL_SAMPLE = (('CHUYEN_NHUONG_MOT_PHAN', 'chuyển quyền MỘT PHẦN'), ('MA_KHONG_KHOP', 'KHÁC mã hồ sơ'),
                 ('CHENH_THUA', 'bộ thửa/tờ/diện tích'), ('THIEU_GT', 'Không có GT hợp lệ'))


def assign_error_label(row):
    """Nhãn lỗi chuẩn của một dòng từ cờ hồ sơ + issue tự do → row['_nhan_loi'] (không trùng, giữ thứ tự NHAN_LOI)."""
    has = set(row.get('_nhan_loi') or [])
    if row.get('_loai_ca_ho_so'):
        has.add('THIEU_GIAY_TO_DONG_CHU')
    append = '\n'.join(row.get('_issues') or [])
    has |= {recipient for recipient, pattern in _ERROR_LABEL_SAMPLE if pattern in append}
    recipient = [n for n in ERROR_LABEL if n in has]
    if recipient:
        row['_nhan_loi'] = recipient
    return recipient


@loi_rust.choose('la_cmnd')
def is_id_card(v):
    """Số CMND 9 chữ số."""
    return bool(re.fullmatch(r'\d{9}', str(v or '').strip()))


def to_date(v):
    """date / datetime / 'dd/mm/yyyy' / 'yyyy-mm-dd' → date; khác → None."""
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    s = str(v or '').strip()
    m = re.fullmatch(r'(\d{1,2})\s*/\s*(\d{1,2})\s*/\s*(\d{4})', s)
    try:
        if m:
            return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        if re.fullmatch(r'\d{4}-\d{2}-\d{2}', s):
            return date.fromisoformat(s)
    except ValueError:
        return None
    return None


@loi_rust.choose('so_to_thua')
def sheet_parcel_number(v):
    """T/U theo GCN (cachnhap 05/11/2026): chỉ nhận số ("70", "02", "152a"); "—", "0", "00", "Triệu", "Thôn Bưởi"… → ''."""
    s = str(v or '').strip()
    m = re.fullmatch(r'(\d{1,5})([a-zA-Z]?)', s)
    return s if m and int(m.group(1)) else ''


@loi_rust.choose('chuan_so_vao_so')
def normalize_register_number(v):
    """E: chữ cái đầu (nếu có) + dấu cách + số, bỏ từ "QS" trở đi (cachnhap 05/11/2026): "CH00010" → "CH 00010", "00006 QSDĐ" → "00006",
    "H00011 / 4654 / QĐ-UBND" → "H 00011". Không có chữ số → giữ nguyên (người kiểm sửa)."""
    s = unicodedata.normalize('NFC', str(v or '')).strip()
    q = re.search(r'Q\s*S', s, re.IGNORECASE)
    if q:
        s = s[:q.start()]
    m = re.match(r'\s*([A-ZĐ]{1,3})?[\s.\-]*(\d+)', s.upper())
    if not m:
        return s.strip(' ./-')
    return f'{m.group(1)} {m.group(2)}' if m.group(1) else m.group(2)


def origin(code, issue_date, is_application=False):
    """Nguồn gốc của một loại đất (AB/AG/AL, cachnhap 05/11/2026): sổ đỏ (cấp trước 10/12/2009) / sổ hồng (từ 10/12/2009) × đất ở
    (ONT, ODT: có thu tiền) / loại khác (không thu tiền) — chữ đúng như danh sách chọn. Không nhận được màu bìa từ ảnh nên dùng ngày cấp.
    la_don (dòng đơn ĐKĐĐ chưa có GCN, không có ngày cấp — 21/11/2026, người dùng: "đối với đơn dkdd thì mặc định chọn nguồn gốc theo
    quy tắc" sổ hồng): luôn theo sổ hồng. Không có loại đất, hoặc GCN không có ngày cấp → ''."""
    code, d = str(code or '').strip().upper(), to_date(issue_date)
    if not code or (d is None and not is_application):
        return ''
    return SAMPLE_ORIGIN[('hong' if is_application or d >= PINK_BOOK_DATE else 'do', code in RESIDENTIAL_LAND)]


def apply_origin(row, keep_in_list=False):
    """Điền AB/AG/AL theo Z/AE/AJ và ngày cấp D. giu_trong_danh_sach (Bước 5, sau rà soát): giữ ô người kiểm đã chọn đúng danh sách,
    chỉ tính lại ô trống / ngoài danh sách (bảng rà soát cũ ghi nguyên văn GCN). → [(cột, cũ, mới)] đã đổi."""
    from ocr.don_dkdd import is_ddk_row                       # nhập muộn: don_dkdd nhập module này
    change, is_application = [], is_ddk_row(row)
    in_list = {unicodedata.normalize('NFC', x) for x in ORIGIN_LIST}
    for z, ng in ORIGIN_LEVEL:
        old = str(row.get(ng) or '').strip()
        if keep_in_list and (unicodedata.normalize('NFC', old) in in_list or not str(row.get(z) or '').strip()):
            continue
        is_own_process = origin(row.get(z), row.get('D'), is_application)
        if is_own_process != old and (is_own_process or not keep_in_list):
            row[ng] = is_own_process
            change.append((ng, old, is_own_process))
    return change


def document_column(row):
    """BB = '1' khi AZ có số CMND; BE = '2' khi I là CCCD 12 số (cachnhap 05/11/2026). BC/BD là công thức của mẫu, chỉ giữ khi I là
    CCCD 12 số (excel_report)."""
    return {'BB': '1' if str(row.get('AZ') or '').strip() else '', 'BE': '2' if is_cccd(row.get('I')) else ''}


def _transfer_reason(content):
    """Lý do chuyển quyền theo từ khóa chuyển quyền CUỐI CÙNG của dòng biến động."""
    f = fold(content or '')
    kw = list(TRANSFER_RE.finditer(f))
    if not kw:
        return ''
    segment = f[kw[-1].start():kw[-1].end()]
    return next((recipient for rx, recipient in TRANSFER_REASON if re.search(rx, segment)), '')


# Người nhận đứng TRƯỚC từ khóa chuyển quyền khi câu viết dạng "nhận …" (GCN bìa đỏ cũ, xác nhận của UBND / văn phòng đăng ký): "… nay
# thuộc quyền sử dụng của ông A và bà B … do nhận chuyển nhượng quyền sử dụng đất của hộ ông C" (C là chủ cũ), "Chuyển QSD đất từ hộ bà X
# thành QSD đất của riêng ông Y và bà X; do nhận thỏa thuận phân chia QSD đất chung của hộ gia đình" — người nhận là các tên sau "thuộc
# quyền sử dụng của" / "thành" cuối cùng trước chữ "nhận" ("thành phố", "thành viên" không tính)
RECIPIENT_PATTERN = re.compile(r'(?<![a-z])nhan\s*(?:thoa\s*thuan\s*)?(?:chuyen\s*nhuong|tang\s*cho|thua\s*ke|chuyen\s*quyen|phan\s*chia)')
BEFORE_RECIPIENT_PATTERN = re.compile(r'thuoc\s*quyen\s*su\s*dung\s*cua|(?<![a-z])thanh(?![a-z])(?!\s*(?:pho|vien|lap)(?![a-z]))')
# Dạng thường gặp "<chuyển quyền> … cho <người nhận>": "Chuyển nhượng QSD đất cho ông …", "Tặng cho quyền sử dụng đất cho bà …", "Để thừa
# kế quyền sử dụng đất cho ông …", "… thành tài sản riêng của ông …" — người nhận là các tên từ cụm CUỐI CÙNG trở đi (một mốc có thể gom
# cả lần chuyển quyền trước do bản chép hai cột lẫn dòng)
FOR_PATTERN = re.compile(r'tang\s*cho|(?:thua\s*ke|chuyen\s*nhuong|chuyen\s*quyen|phan\s*chia)[^.;|]{0,60}?(?<![a-z])cho(?![a-z])'
                   r'|tai\s*san\s*rieng\s*cua')
# Chuyển quyền MỘT PHẦN thửa ("Giảm diện tích 845,2 m2 do chuyển nhượng thửa 11 … cho ông D …. Diện tích còn lại của hộ ông B là …"):
# chủ ở trang cấp vẫn là chủ của phần còn lại trên giấy này → không đổi người của dòng
PART_PATTERN = re.compile(r'giam\s*dien\s*tich|(?:dien\s*tich|phan)\s*con\s*lai|mot\s*phan')


def _remove_signature_cell(nd):
    """Dòng biến động chép từ bảng hai cột "Nội dung thay đổi | Xác nhận của cơ quan": ô cột phải (khối chữ ký — chức danh, tên người ký
    viết HOA, ngày; ô trống) chen giữa câu: "… cho bà Nguyễn Thị | PHÓ GIÁM ĐỐC | Hà, sinh năm …", "… do nhận | NGUYỄN VĂN A | phân chia
    …", "… thôn | GIÁM ĐỐC 1988, số CCCD …". Thay ô không có chữ thường (không kể dấu "[không đọc được]" của máy), các chữ HOA đứng đầu
    ô (từ 2 chữ) và dấu | bằng dấu cách — GIỮ NGUYÊN ĐỘ DÀI — để tên, câu chuyển quyền và địa chỉ liền mạch."""
    o = nd.split('|')
    for i in range(1, len(o)):
        owner = o[i].split()
        n = next((j for j, w in enumerate(owner) if not (w.isalpha() and w.isupper() and len(w) > 1)), len(owner))
        if not any(c.islower() for c in o[i].replace('[không đọc được]', '')):
            o[i] = ' ' * len(o[i])
        elif n >= 2:                      # "PHÓ GIÁM ĐỐC Đỗ Thị …": bỏ phần chữ HOA đầu ô
            end = re.match(r'\s*' + r'\s+'.join(map(re.escape, owner[:n])), o[i]).end()
            o[i] = ' ' * end + o[i][end:]
    return ' '.join(o)


def _recipient(cert):
    """→ (người nhận, một_phần). Người nhận ở biến động chuyển quyền cuối cùng trên GCN, mỗi người một dict như một chủ của cert['chu']
    ('value', 'tien_to', 'sinh_nam', 'ngay_sinh', 'so_giay_to', 'la_ho', 'src'… — bản ghi cùng tên đủ thông tin nhất máy đọc trong phần
    Những thay đổi, bù năm sinh / ngày sinh / số giấy tờ đọc ngay sau tên trong dòng biến động) kèm 'dia_chi' và 'ly_do'; rỗng nếu không
    có chuyển quyền hoặc không xác định được người nhận. một_phần: lần chuyển quyền cuối chỉ chuyển một phần thửa (MOT_PHAN_F) → không
    có người nhận.
    Tên: theo kiểu câu (NHAN_F: trước chữ "nhận"; CHO_F: từ cụm "… cho" cuối) trên dòng đã bỏ ô chữ ký chen giữa (_bo_o_chu_ky); không
    khớp kiểu nào → tên máy đọc sau từ khóa chuyển quyền cuối, rồi mọi tên của mốc (extract: 'ten_cuoi', 'ten'). Danh xưng (Ông / Bà /
    Hộ ông) theo lần nhắc ở chỗ ghi người nhận.
    Số: bản ghi cùng tên (số đính chính nếu có), rồi số ngay sau tên, rồi số giấy tờ đọc được trong dòng biến động (theo thứ tự).
    Địa chỉ: "Địa chỉ (thường trú) (tại): thôn …" đứng sau tên người đó trong dòng biến động (không có thì địa chỉ cuối cùng của dòng)."""
    for ev in reversed(cert.get('bien_dong', []) if cert else []):
        nd = _remove_signature_cell(ev.get('noi_dung', '') or '')
        fnd = fold(nd)
        if not (ev.get('ten') and TRANSFER_RE.search(fnd)):
            continue
        if PART_PATTERN.search(fnd):
            return [], True
        name = list(OWNER_RE.finditer(nd))
        nh, wait = list(RECIPIENT_PATTERN.finditer(fnd)), list(FOR_PATTERN.finditer(fnd))
        if nh and not any(m.start() >= nh[-1].end() for m in wait):
            first = max((m.end() for m in BEFORE_RECIPIENT_PATTERN.finditer(fnd, 0, nh[-1].start())), default=0)
            ms = [m for m in name if first <= m.start() < nh[-1].start()]
            if not ms:                    # tên sau chữ "nhận … của" là chủ cũ: không đoán người nhận
                return [], False
        else:
            ms = [m for m in name if wait and m.start() >= wait[-1].start()]
        names = list(dict.fromkeys([re.sub(r'\s+', ' ', m.group(2)) for m in ms])) or list(dict.fromkeys(ev.get('ten_cuoi') or ev['ten']))
        vt = {norm_name(re.sub(r'\s+', ' ', m.group(2))): m for m in ms or name}     # lần nhắc cuối của mỗi tên
        ev_number = ev.get('so_giay_to') or []
        dcs = [(m.start(1), re.sub(r'\s+', ' ', nd[m.start(1):m.end(1)]).strip(' ,.')) for m in RECIPIENT_ADDRESS_PATTERN.finditer(fnd)]
        reason = _transfer_reason(nd)
        out = []
        for i, n in enumerate(names):
            same = [o for o in cert['chu'] if o.get('trong_bien_dong') and norm_name(o['value']) == norm_name(n)]
            o = max(reversed(same), key=lambda o: bool(o.get('so_giay_to')) + bool(o.get('sinh_nam')), default=None)
            m = vt.get(norm_name(n))
            p, prefix = (m.start(), m.group(1)) if m else (0, '')
            person = dict(o) if o else {'value': n, 'src': ev.get('src')}
            if prefix or not o:
                person.update(tien_to=prefix, la_ho=prefix.lower().startswith('h'))
            if m:                         # năm sinh / ngày sinh / số giấy tờ ngay sau tên, tới người kế tiếp (như extract._owners_from)
                after = fnd[m.end():min([m.end() + 200] + [x.start() for x in name if x.start() > m.start()])]
                read = {'sinh_nam': (x := BIRTH_YEAR_PATTERN.search(after)) and x.group(1),
                       'ngay_sinh': (x := GCN_BIRTH_DATE_PATTERN.search(after)) and parse_date(x.group(1)),
                       'so_giay_to': (x := GCN_ID_PATTERN.search(after)) and re.sub(r'\s', '', x.group(1))}
                person.update({k: v for k, v in read.items() if v and not person.get(k) and not (k == 'so_giay_to' and person.get('so_giay_to_dinh_chinh'))})
            if not (person.get('so_giay_to_dinh_chinh') or person.get('so_giay_to')) and len(names) == len(ev_number):
                person['so_giay_to'] = ev_number[i]
            person['dia_chi'] = next((d for s, d in dcs if s > p), dcs[-1][1] if dcs else '')
            person['ly_do'] = reason
            out.append(person)
        return out, False
    return [], False


def _current_owner(recipient, original_owner):
    """GCN có chuyển quyền (10/11/2026): người nhận ở lần chuyển quyền cuối là chủ sử dụng pháp lý hiện tại → người của dòng (H–N) thay
    chủ ở trang cấp. → (người của dòng, chủ cũ không lập dòng). Người nhận cũng là một chủ ở trang cấp (cùng tên, kể cả tên trước đính
    chính — hộ phân chia cho chủ hộ, tài sản chung thành riêng): giữ thông tin trang cấp (tên đã đính chính, số giấy tờ, năm sinh, địa
    chỉ — in rõ hơn), phần trang cấp không ghi lấy ở dòng biến động; danh xưng / hộ hay cá nhân theo dòng biến động (M/N theo người nhận)."""
    out, labeled = [], set()
    for x in recipient:
        corner = next((o for o in original_owner if norm_name(x['value']) in {norm_name(o['value']), norm_name(o.get('ten_goc'))}), None)
        if corner is not None:
            labeled.add(id(corner))
            x = {**x, **{k: v for k, v in corner.items() if v not in ('', None) and k not in ('tien_to', 'la_ho', 'ho_gia_dinh')}}
        out.append(x)
    return out, [o for o in original_owner if id(o) not in labeled]


def _gcn_gender(prefix):
    """Giới tính theo danh xưng trên GCN ("Ông"/"Bà", "Hộ ông"/"Hộ bà"); "Hộ ông (bà)" hay không rõ → ''."""
    f = fold(prefix or '')
    has_mr, has_mrs = bool(re.search(r'\bong\b', f)), bool(re.search(r'\bba\b', f))
    return 'Nam' if has_mr and not has_mrs else 'Nữ' if has_mrs and not has_mr else ''


def _parcel_land_type(parcel, land_use, gcn_origin, term):
    """Tối đa 3 loại đất của một thửa ({'ds': [md…], 'du': phần thừa, 'Z', 'AA', 'AE', 'AF', 'AJ', 'AK'}). Bảng thửa ghi theo dòng (mẫu
    2009 nhiều thửa: 'muc_dich' của thửa; bảng mẫu 2003: 'muc_dich_ds' các loại của thửa) → theo đúng thửa; còn lại dùng loại đất chung
    của GCN (mẫu 2024 "Loại đất: A 300,0; B 256,1; C 20,0"). Loại 1 thiếu diện tích riêng thì lấy diện tích thửa."""
    out = {'ds': list(land_use), 'du': [], 'AB_gcn': gcn_origin, '_thoi_han': term}
    if parcel and parcel.get('muc_dich_ds'):
        out['ds'] = list(parcel['muc_dich_ds'])
    elif parcel and parcel.get('muc_dich'):
        out['ds'] = [dict(parcel['muc_dich'], dien_tich=None)]
        out['AB_gcn'] = (parcel.get('nguon_goc') or {}).get('value') or gcn_origin
        out['_thoi_han'] = (parcel.get('thoi_han') or {}).get('value') or term
    out['ds'], out['du'] = out['ds'][:3], out['ds'][3:]
    for i, (z, a) in enumerate(LAND_TYPE_LEVEL):
        md = out['ds'][i] if i < len(out['ds']) else None
        out[z] = (md.get('ma') or '') if md else ''
        if md and md.get('dien_tich') is not None:
            out[a] = md['dien_tich']
        elif i == 0 and parcel and parcel['dien_tich']['value'] not in ('', None):
            out[a] = parcel['dien_tich']['value']
        else:
            out[a] = ''
    return out


def _write_land_type(r, land_type):
    """Ghi chú + nguồn ô cho Z/AE/AJ: mã quy đổi từ ký hiệu cũ (T → ONT, Vườn → CLN…) → ô tô vàng + ghi chú; chưa có mã → ghi chú;
    mã ngoài danh sách chọn của mẫu → ghi chú; thửa hơn 3 loại đất → ghi chú phần còn lại."""
    for (col, _), md in zip(LAND_TYPE_LEVEL, land_type['ds']):
        if md.get('quy_doi'):
            r['_fields_src'][col] = dict(md.get('src') or {}, conf=0)
            r['_issues'].append(f'Cột {col} = {md["ma"]} quy đổi từ ký hiệu cũ "{md["raw"]}" trên GCN — xem lại mã loại đất')
        elif not md.get('ma'):
            r['_issues'].append(f'Mục đích sử dụng ghi "{md["raw"]}": chưa có mã tương ứng, điền {col} theo quy định hiện hành')
        if md.get('ma') and md['ma'] not in SAMPLE_LAND_TYPE_CODE:
            r['_issues'].append(f'Cột {col} = {md["ma"]} không có trong danh sách chọn của mẫu ({", ".join(SAMPLE_LAND_TYPE_CODE)}): xem lại')
    if land_type.get('du'):
        r['_issues'].append(f'Thửa ghi {len(land_type["du"]) + 3} loại đất; báo cáo chỉ có 3 cột loại đất, phần còn lại: '
                            + '; '.join(f'{m["raw"]} {m.get("dien_tich") or ""}'.strip() for m in land_type['du']))


def _legal_entity(owners):
    """M theo GCN gốc (cachnhap 05/11/2026, kể cả GCN đã chuyển quyền): dòng tên chủ ghi "Hộ ông", "Hộ bà", "Hộ ông (bà)" hoặc "Hộ gia
    đình: Ông/Bà …" → Hộ gia đình; không phải hộ: 1 người → Cá nhân, từ 2 người → Vợ chồng. Không có chủ → ''."""
    if not owners:
        return ''
    if any(o.get('la_ho') or o.get('ho_gia_dinh') for o in owners):
        return 'Hộ gia đình'
    return 'Cá nhân' if len(owners) == 1 else 'Vợ chồng'


def _role(legal_entity, owners, i, k):
    """N (cachnhap 05/11/2026): Hộ gia đình — người đứng sau "Hộ ông/Hộ bà" (không có thì người đầu) là Chủ hộ, người kế là Vợ (Nữ) /
    Chồng (Nam), từ người thứ 3 là Thành viên; Cá nhân → Cá nhân; Vợ chồng → Chồng (Nam) / Vợ (Nữ). Giới tính trống → ''."""
    vo_chong = {'Nam': 'Chồng', 'Nữ': 'Vợ'}.get(k, '')
    if legal_entity == 'Cá nhân':
        return 'Cá nhân'
    if legal_entity == 'Vợ chồng':
        return vo_chong
    if legal_entity == 'Hộ gia đình':
        owner = next((j for j, o in enumerate(owners) if o.get('la_ho')), 0)
        if i == owner:
            return 'Chủ hộ'
        return vo_chong if [j for j in range(len(owners)) if j != owner].index(i) == 0 else 'Thành viên'
    return ''


def _exact_name(a, b):
    """Hai tên giống hệt kể cả dấu (NFC, không phân biệt hoa thường, gộp khoảng trắng)."""
    def k(x):
        return ' '.join(unicodedata.normalize('NFC', str(x or '')).casefold().split())
    return k(a) == k(b)


def _original_owner(cert, issues):
    """Chủ ở trang cấp (không thuộc phần Những thay đổi), mỗi tên một lần, đã áp tên đính chính của trang Những thay đổi (cột H lấy tên
    đã đính chính — cachnhap 05/11/2026). Bản sao, không sửa cert."""
    out, seen = [], set()
    for o in (cert or {}).get('chu', []):
        k = norm_name(o['value'])
        if o.get('trong_bien_dong') or not k or k in seen:
            continue
        seen.add(k)
        out.append(dict(o))
    for dc in (cert or {}).get('dinh_chinh_ten', []):
        old, is_own_process = norm_name(dc.get('cu')), norm_name(dc.get('moi'))
        if not is_own_process or any(_exact_name(o['value'], dc['moi']) for o in out):
            continue                      # so CÓ dấu: đính chính chỉ đổi dấu ("Thủy" → "Thúy") vẫn áp
        destination = ([o for o in out if old and norm_name(o['value']) == old]
                or [o for o in out if old and (norm_name(o['value']).endswith(' ' + old) or old.endswith(' ' + norm_name(o['value'])))]
                or [o for o in out if _names_close(o['value'], dc['moi'])]
                or [o for o in out if norm_name(o['value']).split()[-1:] == is_own_process.split()[-1:]])
        if len(destination) == 1:
            o = destination[0]
            issues.append(f'Đính chính tên ở trang Những thay đổi: "{o["value"]}" → "{dc["moi"]}" (cột H lấy tên đã đính chính)')
            o['ten_goc'], o['value'] = o['value'], dc['moi']
            if dc.get('src'):
                o['src'] = dc['src']
        else:
            issues.append(f'Biến động đính chính tên thành "{dc["moi"]}"' + (f' (tên cũ "{dc["cu"]}")' if dc.get('cu') else '')
                          + ': không xác định được chủ nào trên GCN — xem ảnh, sửa H')
    return out


def _merge_id_docs(owners, id_doc_persons):
    """Thẻ GT của từng chủ trên GCN: cùng tên (kể cả tên trước đính chính), hoặc cùng số giấy tờ (CCCD 12 số / CMND 9 số = 9 số cuối
    CCCD), hoặc tên gần giống (OCR sai một chữ). Mỗi thẻ dùng một lần. → ({id(chủ): (thẻ, cách khớp)}, [thẻ không khớp chủ nào])."""
    remaining, out = list(id_doc_persons), {}
    for o in owners:
        name = {norm_name(o['value']), norm_name(o.get('ten_goc'))} - {''}
        number = {n for n in (str(o.get('so_giay_to') or ''), str(o.get('so_giay_to_dinh_chinh') or '')) if n}
        method, p = 'tên', next((p for p in remaining if norm_name(p['ho_ten']['value']) in name), None)
        if p is None:
            method, p = 'số giấy tờ', next((p for p in remaining if (n := str(p.get('so_dinh_danh') or ''))
                                          and (n in number or (len(n) == 12 and n[-9:] in number))), None)
        if p is None:
            method, p = 'tên gần giống', next((p for p in remaining if any(_names_close(t, p['ho_ten']['value']) for t in name)), None)
        if p is not None:
            remaining.remove(p)
            out[id(o)] = (p, method)
    return out, remaining


def _id_doc_card(p):
    """Mô tả ngắn một thẻ GT cho ghi chú: tên, số, ngày sinh."""
    ns = p['ngay_sinh']['value']
    return ', '.join(str(x) for x in (p['ho_ten']['value'], p.get('so_dinh_danh'),
                                       ns.strftime('%d/%m/%Y') if isinstance(ns, date) else p['ngay_sinh'].get('raw')) if x) or '(không đọc được)'


REL_ID_DOC_OTHER_PERSON = 'Trên GCN; thẻ GT là người sử dụng hiện tại (O/P/Q)'


def _current_user(p):
    """O/P/Q từ thẻ GT của người khác (không phải chủ trên GCN): O tên trên thẻ viết hoa chữ đầu, P số định danh, Q địa chỉ thường trú
    đổi sang 2 cấp mới (dia_chi.two_levels; không đổi được → nguyên văn + 'ly_do_q'). Không có thẻ → trống."""
    if p is None:
        return {'O': '', 'P': '', 'Q': '', 'ly_do_q': ''}
    name = ' '.join(w[:1].upper() + w[1:].lower() for w in str(p['ho_ten']['value'] or '').split())
    tt = p['thuong_tru']['value'] or ''
    q = dia_chi.two_levels(tt) if tt else {'X': '', 'ok': False, 'ly_do': 'thẻ GT không ghi / không đọc được nơi thường trú'}
    return {'O': name, 'P': str(p.get('so_dinh_danh') or ''), 'Q': q['X'], 'ly_do_q': '' if q['ok'] else q['ly_do']}


def _gcn_id_card(o, owners_amend):
    """AZ: số CMND (9 số) ghi trên GCN của chủ này — trang cấp, số đính chính, hoặc người cùng tên trong phần Những thay đổi."""
    same = [x for x in owners_amend if norm_name(x['value']) in {norm_name(o['value']), norm_name(o.get('ten_goc'))}]
    for x in [o] + same:
        for n in (x.get('so_giay_to'), x.get('so_giay_to_dinh_chinh')):
            if is_id_card(n):
                return str(n)
    return ''


def build_rows(dossier_code, id_doc_persons, id_doc_orphans, cert, files):
    """→ (rows, issues) cho một hồ sơ. rows là dict theo cột báo cáo (chữ cột Excel).
    Quy tắc cột theo cachnhap.txt (05/11/2026): mỗi người có tên trên GCN (trang cấp, tên đã đính chính) một dòng × mỗi thửa; GCN có
    chuyển quyền → người của dòng là người nhận ở lần chuyển quyền cuối, chủ cũ không lập dòng, O/P/Q/R để trống (10/11/2026). Thẻ GT
    chỉ dùng cho I/J khi cùng người với H; không chuyển quyền và không thẻ nào khớp chủ → O/P/Q theo thẻ (14/11/2026)."""
    # Lỗi trang + thiếu thửa từ extract; hai thông báo số phát hành/ngày cấp sẽ do hàm chọn ứng viên bên dưới ghi
    issues = [i for i in (cert.get('issues', []) if cert else [])
              if not i.startswith(('Không đọc được số phát hành', 'Không đọc được ngày cấp'))]
    gcn_file = ', '.join(files.get('GCN', []))
    id_doc_file = ', '.join(files.get('GT', []))

    serial = issue_date = sv = None
    register_number = ''
    parcels = []
    owners_amend = []
    parcel_address = term = gcn_origin = ''
    land_use = []
    if cert:
        serial, n1 = _pick_serial(cert, dossier_code)
        issue_date, n2 = _issue_date(cert)
        sv, n3 = _pick_register_number(cert)
        register_number = normalize_register_number(sv['value']) if sv else ''
        for n in (n1, n2, n3):
            if n:
                issues.append(n)
        parcels = cert['thua']
        owners_amend = [o for o in cert['chu'] if o.get('trong_bien_dong')]
        dc, _ = _pick(cert['dia_chi_thua'], prefer=lambda c: not c.get('suy_ra'))   # dòng "Địa chỉ thửa đất" thật đi trước
        parcel_address = dc['value'] if dc else ''
        if dc and dc.get('suy_ra'):
            issues.append(f'Địa chỉ thửa suy ra từ dòng thôn in rời trên GCN mẫu 2003 ("{dc["value"]}"): xem lại ảnh')
        # Mẫu 2024 ghi "Loại đất: <loại 1> <DT1>; <loại 2> <DT2>; <loại 3> <DT3>" → Z/AA, AE/AF, AJ/AK
        md_list = [m for m in cert['muc_dich'] if m.get('dien_tich') is not None]
        n4 = ''
        if md_list:
            land_use = md_list
        else:
            md, n4 = _pick(cert['muc_dich'], prefer=lambda c: bool(c.get('ma')))   # ưu tiên dòng đã ra mã (LUA, ODT...)
            land_use = [md] if md else []
        th, _ = _pick(cert['thoi_han'])
        term = th['value'] if th else ''
        ng, _ = _pick(cert['nguon_goc'])
        gcn_origin = ng['value'] if ng else ''
        if n4:
            issues.append('Mục đích sử dụng: ' + n4)
        if cert['bien_dong']:
            issues.append('Có ' + str(len(cert['bien_dong'])) + ' dòng biến động/đính chính: ' +
                          ' | '.join(f"{b.get('value') or b.get('raw')}: {b.get('noi_dung', '')[:120]}" for b in cert['bien_dong']))
        if len(cert['thua']) > 1:
            issues.append(f'GCN có {len(cert["thua"])} bộ thửa/tờ/diện tích đọc được (nhiều thửa hoặc thửa lịch sử): kiểm tra')
    else:
        issues.append('Không có file GCN hợp lệ trong hồ sơ')
    if not id_doc_persons:
        issues.append('Không có GT hợp lệ hoặc không đọc được thẻ nào')

    owners = _original_owner(cert, issues)
    # Cùng tên ở mục cấp lần đầu và mục biến động: số khác nhau thì cảnh báo (dùng số trang cấp)
    root_by_name = {norm_name(o.get('ten_goc') or o['value']): o for o in owners}
    for o in owners_amend:
        base = root_by_name.get(norm_name(o['value']))
        if base is not None and o.get('so_giay_to') and base.get('so_giay_to') \
                and o['so_giay_to'] != base['so_giay_to'] and o['so_giay_to'] != base.get('so_giay_to_dinh_chinh'):
            issues.append(f'"{o["value"]}": số giấy tờ ở phần biến động ({o["so_giay_to"]}) khác trang cấp ({base["so_giay_to"]}); dùng trang cấp, xem ảnh')

    # Trang Những thay đổi có chuyển quyền (chuyển nhượng, tặng cho, thừa kế, phân chia…): người nhận ở lần cuối là chủ sử dụng pháp lý
    # hiện tại → người của dòng (H–N) thay chủ ở trang cấp, chủ cũ không lập dòng; O/P/Q/R ("người sử dụng hiện tại không phải chủ pháp
    # lý" của mẫu) máy không điền (người dùng chốt 10/11/2026; từ 05/11 đến 09/11/2026 chủ ở trang cấp giữ H, người nhận ở O/P/Q/R)
    recipient, partial = _recipient(cert)
    old_owner = []
    if partial:
        issues.append('Trang Những thay đổi ghi chuyển quyền MỘT PHẦN thửa (giảm diện tích / phần còn lại): H–N giữ chủ ở trang cấp — xác '
                      'minh chủ sử dụng và diện tích còn lại')
    if recipient:
        owners, old_owner = _current_owner(recipient, owners)
        issues.append(f'GCN có chuyển quyền ({recipient[0]["ly_do"]}): H–N ghi người nhận ở lần thay đổi cuối'
                      + (f'; chủ cũ không lập dòng: {", ".join(o["value"] for o in old_owner)}' if old_owner else ''))
    id_doc_of, remaining_id_docs = _merge_id_docs(owners, id_doc_persons)
    old_card, remaining_id_docs = _merge_id_docs(old_owner, remaining_id_docs)
    if old_card:
        issues.append('Thẻ GT của chủ cũ (đã chuyển quyền, không lập dòng): ' + '; '.join(_id_doc_card(p) for p, _ in old_card.values()))
    # GT là giấy tờ của người khác (người dùng chốt 14/11/2026): GCN không có chuyển quyền và không thẻ nào khớp chủ trên GCN → H–N vẫn
    # theo GCN, O/P/Q là người trên thẻ (người sử dụng hiện tại). Nhiều chủ / nhiều thẻ ghép theo thứ tự (chủ thứ nhất ↔ thẻ thứ nhất…):
    # thẻ thừa chỉ ghi chú, chủ thừa để trống O/P/Q. Có thẻ khớp chủ thì thẻ lạ chỉ ghi chú như cũ
    owner_count = [(str(n), o['value']) for o in owners for n in (o.get('so_giay_to'), o.get('so_giay_to_dinh_chinh')) if n]

    def hint(p):                         # số lệch đúng 1 chữ số với số của một chủ: OCR có thể sai 1 số ở một phía — chỉ gợi ý
        n = str(p.get('so_dinh_danh') or '')
        assign = [f'{name} ({s})' for s, name in owner_count if n and len(s) == len(n) and sum(a != b for a, b in zip(s, n)) == 1]
        cut = [o['value'] for o in owners if _truncated_name(o['value'], p['ho_ten']['value'])]
        return ((f' — số gần giống chủ GCN {", ".join(assign)}: lệch 1 chữ số, xem ảnh' if assign else '')
                + (f' — tên thẻ trùng phần đầu tên chủ GCN máy đọc là "{", ".join(cut)}" (tên GCN có thể đọc cụt / thừa chữ): có thể '
                   'cùng người, xem ảnh và sửa H' if cut else '')
                + ('' if norm_name(p['ho_ten']['value']) else ' — thẻ không đọc được họ tên: không rõ có phải chủ trên GCN, xem ảnh'))
    # Tên chủ GCN đọc cụt / thừa chữ ("Nguyễn Hữu" ↔ thẻ "Nguyễn Hữu Chào"): không đủ căn cứ coi thẻ là người khác → cả hồ sơ không điền
    # O/P/Q. Thẻ không đọc được họ tên (CMND cũ — không ghép được theo tên chưa chắc là người khác; điền thì ra P/Q mà O trống): riêng
    # thẻ đó không ghép vào O/P/Q, chỉ ghi chú; thẻ có tên trong cùng hồ sơ vẫn ghép theo thứ tự
    suspected_same_person = any(_truncated_name(o['value'], p['ho_ten']['value']) for o in owners for p in remaining_id_docs)
    has_name = [p for p in remaining_id_docs if norm_name(p['ho_ten']['value'])]
    current_user = {}
    if owners and has_name and not id_doc_of and not recipient and not partial and not suspected_same_person:
        current_user = {id(o): p for o, p in zip(owners, has_name)}
        merged = has_name[:len(owners)]
        issues.append('GT là giấy tờ của người khác, GCN không có chuyển quyền: O/P/Q ghi người trên thẻ GT (người sử dụng hiện tại): '
                      + '; '.join(_id_doc_card(p) + hint(p) for p in merged))
        remaining_id_docs = [p for p in remaining_id_docs if not any(p is x for x in merged)]
    if remaining_id_docs and owners:                 # không đọc được chủ nào trên GCN: thẻ GT thành dòng riêng (bên dưới), không ghi chú này
        issues.append('Thẻ GT không khớp người nào trên GCN (không lập dòng): ' + '; '.join(_id_doc_card(p) + hint(p) for p in remaining_id_docs))
    for o in id_doc_orphans:
        issues.append('Thẻ GT không đọc được số định danh (không lập dòng)'
                      + (f': {o.get("file", "")} trang {o.get("page", "")}' if isinstance(o, dict) and o.get('file') else ''))
    if owners_amend and not recipient and not partial:
        issues.append('Phần Những thay đổi có tên người nhưng không nhận ra chuyển quyền: xác minh chủ sử dụng hiện tại (H)')

    legal_entity = _legal_entity(owners)
    if owners:
        person = [(o, *id_doc_of.get(id(o), (None, ''))) for o in owners]
    elif id_doc_persons:
        person = [(None, p, 'chỉ GT') for p in id_doc_persons]
    else:
        person = [(None, None, '')]
    dc_chung = next((o['dia_chi'] for o in owners if o.get('dia_chi')), '')
    rows = []
    targets = parcels or [None]
    for i, (o, id_doc, method) in enumerate(person):
        sd = current_user.get(id(o)) if o is not None else None
        opq = _current_user(sd)
        if sd is not None:
            rel = REL_ID_DOC_OTHER_PERSON
        elif o is not None:
            rel = {'tên': 'Chủ trên GCN', 'số giấy tờ': 'Chủ trên GCN (khớp theo số giấy tờ, tên GCN đọc khác)',
                   'tên gần giống': f'Chủ trên GCN (tên GCN đọc là "{o["value"]}", gần giống thẻ — xem ảnh)'}.get(method, 'Trên GCN, thiếu GT')
        else:
            rel = 'Không đọc được tên chủ trên GCN, chỉ có GT' if id_doc else 'Không đọc được người nào'
        gcn_number = (o.get('so_giay_to_dinh_chinh') or o.get('so_giay_to') or '') if o else ''
        id_doc_number = str(id_doc.get('so_dinh_danh') or '') if id_doc and o else ''
        id_doc_birth_year = id_doc['ngay_sinh']['value'] if id_doc and o else None
        k_gcn = _gcn_gender(o.get('tien_to')) if o else ''
        k = k_gcn or (id_doc['gioi_tinh']['value'] if id_doc and o else '') or ''
        l_ = (o.get('dia_chi') or dc_chung) if o else ''
        id_doc_list = not l_ and id_doc is not None and o is not None and bool(id_doc['thuong_tru']['value'])
        if id_doc_list:
            l_ = id_doc['thuong_tru']['value']
        for parcel in targets:
            land_type = _parcel_land_type(parcel, land_use, gcn_origin, term)
            t_raw = parcel['so_to']['value'] if parcel else ''
            u_raw = parcel['so_thua']['value'] if parcel else ''
            r = {
                'B': None, 'C': serial['value'] if serial else '',
                'D': issue_date['value'] if issue_date and isinstance(issue_date['value'], date) else '',
                'E': register_number,
                'H': o['value'] if o else '',
                # I/J (cachnhap 05/11/2026, thay quyết định 03/11): thẻ GT cùng người với H → CCCD 12 số / ngày sinh trên GT; không
                # có → số giấy tờ / năm sinh (ngày sinh nếu in đủ) trên GCN; không có → trống
                'I': id_doc_number if is_cccd(id_doc_number) else gcn_number,
                'J': id_doc_birth_year if isinstance(id_doc_birth_year, date) else ((o.get('ngay_sinh') or o.get('sinh_nam') or '') if o else ''),
                'K': k, 'L': l_,
                'M': legal_entity, 'N': _role(legal_entity, owners, i, k) if o else '',
                'O': opq['O'], 'P': opq['P'], 'Q': opq['Q'], 'R': '',
                'T': sheet_parcel_number(t_raw), 'U': sheet_parcel_number(u_raw),
                'X': parcel_address,
                'Z': land_type['Z'], 'AA': land_type['AA'], 'AB': '', 'AE': land_type['AE'], 'AF': land_type['AF'], 'AG': '', 'AJ': land_type['AJ'], 'AK': land_type['AK'], 'AL': '',
                'AY': 'Loại 4',
                'AZ': _gcn_id_card(o, owners_amend) if o else '',
                '_ma_ho_so': dossier_code, '_file_gcn': gcn_file, '_file_gt': id_doc_file, '_rel': rel,
                '_so_trang': f"{len(cert['trang']) if cert else 0} / {sum(1 for _ in id_doc_persons) and files.get('_gt_pages', 0)}",
                '_thoi_han': land_type['_thoi_han'],
                '_muc_dich_raw': land_type['ds'][0]['raw'] if land_type['ds'] else '',
                '_nguon_goc_gcn': land_type['AB_gcn'],
                '_sinh_nam_gcn': o.get('sinh_nam', '') if o else '',
                '_issues': [], '_fields_src': {},
            }
            apply_origin(r)
            if opq['ly_do_q']:              # địa chỉ trên thẻ không đổi được sang 2 cấp: giữ nguyên văn, ô Q tô vàng
                r['_fields_src']['Q'] = {'conf': 0}
                r['_issues'].append(f'Cột Q giữ địa chỉ thường trú như thẻ GT, chưa đổi được sang 2 cấp: {opq["ly_do_q"]}')
            if o is not None:
                r['_fields_src']['H'] = o.get('src')
                if o.get('status') == 'mo':
                    r['_issues'].append('Cột H đọc mờ (độ tin cậy thấp), đối chiếu ảnh')
                if id_doc is not None and r['I'] == id_doc_number and gcn_number and gcn_number != id_doc_number:
                    r['_issues'].append(f'I theo CCCD trên thẻ GT ({id_doc_number}); GCN ghi {gcn_number}')
                elif id_doc is not None and id_doc_number and not is_cccd(id_doc_number):
                    r['_issues'].append(f'Thẻ GT ghi số {id_doc_number} (không phải CCCD 12 số): I lấy số trên GCN')
                if not r['I']:
                    r['_issues'].append('Không có CCCD trên thẻ GT cùng tên và GCN không ghi / không đọc được số giấy tờ: để trống I')
                if not r['J']:
                    r['_issues'].append('Không có ngày sinh trên thẻ GT cùng tên và GCN không ghi / không đọc được năm sinh: để trống J')
                elif not isinstance(r['J'], date):
                    r['_issues'].append(f'GCN chỉ ghi năm sinh: J ghi năm {r["J"]}')
                if not k:
                    r['_issues'].append(f'Danh xưng trên GCN "{o.get("tien_to") or ""}" không rõ giới tính: điền K')
                elif not k_gcn:
                    r['_issues'].append(f'Cột K theo thẻ GT vì danh xưng trên GCN "{o.get("tien_to") or ""}" không rõ giới tính')
                if id_doc_list:
                    r['_issues'].append('GCN không ghi / không đọc được địa chỉ thường trú: L lấy theo thẻ GT, xem lại')
                elif not l_:
                    r['_issues'].append('GCN không ghi / không đọc được địa chỉ thường trú: để trống L')
                if legal_entity and not r['N']:
                    r['_issues'].append(f'Không xác định được vai trò ({legal_entity}, giới tính trống): điền N')
            elif id_doc is not None:
                r['_issues'].append(f'Không đọc được tên chủ trên GCN: H/I/J… để trống; thẻ GT ghi {_id_doc_card(id_doc)}')
            if id_doc is not None and o is not None:
                for iss in id_doc.get('issues', []):
                    r['_issues'].append(iss)
            if rel not in ('Chủ trên GCN',):
                r['_issues'].append(rel)
            if serial:
                r['_fields_src']['C'] = serial.get('src')
                if serial.get('status') == 'mo':
                    r['_issues'].append('Số phát hành đọc mờ')
            if issue_date:
                r['_fields_src']['D'] = issue_date.get('src')
            if sv:
                r['_fields_src']['E'] = sv.get('src')      # độ tin cậy thấp (đọc lại viết tay khác) → ô tô vàng
            if parcel:
                for kc, fld, v in (('T', parcel['so_to'], r['T']), ('U', parcel['so_thua'], r['U']), ('AA', parcel['dien_tich'], r['AA'])):
                    r['_fields_src'][kc] = fld.get('src')
                    if fld.get('raw') and fld.get('value') in ('', None):
                        r['_issues'].append(f'Cột {kc}: đọc "{fld["raw"]}" nhưng không chuẩn hóa được, để trống')
                    elif kc in ('T', 'U') and fld.get('value') not in ('', None) and not v:
                        r['_issues'].append(f'Cột {kc}: GCN ghi "{fld["value"]}" (không phải số tờ/thửa): để trống')
            if any(r[z] for z, _ in ORIGIN_LEVEL) and not r['D']:
                r['_issues'].append('Chưa có ngày cấp (D) để xác định sổ đỏ / sổ hồng: AB/AG/AL để trống, điền theo màu GCN')
            _write_land_type(r, land_type)
            r['_issues'] += issues
            apply_bddc_address(r)
            if r['_ly_do_vw']:
                r['_issues'].append(r['_ly_do_vw'])
            rows.append(r)
    _apply_viet_yen_skill(rows, owners, id_doc_of, cert, recipient, issues)
    return rows, issues


def _apply_viet_yen_skill(rows, owners, id_doc_of, cert, recipient, issues):
    """Quy tắc skill OCR Việt Yên (16/12/2026): (1) T (đất ở cũ) theo TDP — Dục Quang ODT, còn lại ONT (phân loại địa bàn 9:
    Dục Quang 612/613 ODT, TDP khác gần như toàn ONT); (2) chủ đã mất chưa đăng ký thừa kế → I = Chết, O/P/Q người nhận (đã ghép
    theo thẻ GT người khác), R = Thừa kế, nhãn THUA_KE_CAN_XAC_MINH + CẦN SOÁT; (3) đồng chủ (≥2 người) thiếu GT của một người →
    loại CẢ hồ sơ (_loai_ca_ho_so, classify/ly_do_xem_lai tính chưa đạt), trừ khi đã chuyển toàn bộ quyền cho một người (nhan 1 người)
    hoặc chủ đã mất theo (2). Mọi dòng gắn nhãn lỗi chuẩn."""
    import os
    unit = fold(os.environ.get(UNIT_ENV) or '')
    change_event = ' '.join(fold(b.get('noi_dung', '')) for b in (cert or {}).get('bien_dong', []))
    back_text = bool(re.search(r'da\s*(chet|mat)\b|qua\s*doi', change_event)) and (not recipient or 'chua dang ky' in change_event or 'chua lam' in change_event)
    missing_id_doc_owner_row = len(owners) >= 2 and not back_text and any(id(o) not in id_doc_of for o in owners)
    for r in rows:
        if str(r.get('_muc_dich_raw') or '').strip().upper() == 'T' and r.get('Z') == 'ONT' \
                and ('duc quang' in unit or 'duc quang' in fold(r.get('X') or '')):
            r['Z'] = 'ODT'
            r['_issues'].append('Cột Z = ODT: ký hiệu cũ "T" (đất ở) ở TDP Dục Quang ra ODT theo phân loại địa bàn (TDP khác ONT)')
        if back_text and r.get('H'):
            r['I'] = DEAD_I
            if r.get('O'):
                r['R'] = 'Thừa kế'
            r.setdefault('_nhan_loi', []).append('THUA_KE_CAN_XAC_MINH')
            r['_issues'].append('CẦN SOÁT: chủ trên GCN đã mất, chưa thấy đăng ký thừa kế — I ghi Chết, O/P/Q người nhận, R Thừa kế; '
                                'xác minh quyền thừa kế trước khi đạt chuẩn')
        if missing_id_doc_owner_row:
            r['_loai_ca_ho_so'] = True
            r['_issues'].append('Đồng chủ thiếu giấy tờ của một người: loại cả hồ sơ sang Chưa đạt chuẩn (không giữ dòng người đủ giấy tờ)')
        assign_error_label(r)
    if missing_id_doc_owner_row:
        issues.append('THIEU_GIAY_TO_DONG_CHU: đồng chủ thiếu GT — cả hồ sơ chưa đạt chuẩn')
    if back_text:
        issues.append('THUA_KE_CAN_XAC_MINH: chủ đã mất, cần xác minh thừa kế')


def sheet_conversion_table():
    """Bảng quy đổi tờ GCN → tờ BĐĐC của địa bàn đang chọn (config.convert_sheet: dia_ban.json → config.SHEET_CONVERSION; người dùng chốt 02/11/2026: "tờ < 55 cộng 100" chỉ
    của Việt Yên, mỗi địa bàn một bảng). Địa bàn chưa có bảng → None (V/W để người kiểm điền)."""
    import config
    return config.convert_sheet()

UNIT_ENV = 'GTDD_DON_VI'   # thôn / tổ của phiên đang xử lý (Bước 4 --don-vi, Bước 5 theo manifest 'don_vi') — xã cũ mặc định khi
                             # quy đổi tờ; để ở biến môi trường vì Bước 4 dựng dòng trong tiến trình con (ProcessPoolExecutor)


def set_unit(name):
    """Đặt thôn / tổ của phiên đang xử lý cho quy đổi tờ (bảng quy đổi "thon_xa_cu" — người dùng chốt 06/11/2026: hồ sơ An Đức đều
    thuộc xã Đan Hội cũ). ten rỗng / None → bỏ. → giá trị trước đó (để đặt lại)."""
    import os
    old = os.environ.get(UNIT_ENV)
    if name and str(name).strip():
        os.environ[UNIT_ENV] = str(name).strip()
    else:
        os.environ.pop(UNIT_ENV, None)
    return old


@loi_rust.choose('khoa_dia_danh')
def _k(s):
    """Chuỗi so tên địa danh: NFC → bỏ dấu, chữ thường (fold), mọi ký tự khác chữ / số thành một khoảng trắng."""
    return re.sub(r'[^a-z0-9]+', ' ', fold(unicodedata.normalize('NFC', str(s or '')))).strip()


def _old_commune(original_address, table):
    """Mục xã cũ của bảng có tên trong địa chỉ thửa máy đọc trên GCN (so sau fold, theo cả từ; ưu tiên tên đứng sau "xã" — thôn mới
    trùng tên xã cũ như "Thôn Vũ Xá, xã Cẩm Lý"). Không thấy, hoặc thấy hai xã khác nhau → None. Một xã cũ có nhiều khoảng (ví dụ
    Minh Đức) thì trả mục đầu tiên của tên đó — tờ đang xét thuộc khoảng nào do to_thua_bddc chọn sau (_muc_cua_ten)."""
    a = f' {_k(original_address)} '
    ds = table.get('xa_cu') or []
    for pattern in (' xa {} ', ' {} '):
        replacement = [x for x in ds if pattern.format(_k(x['ten'])) in a]
        if replacement:
            return replacement[0] if len({_k(x['ten']) for x in replacement}) == 1 else None
    return None


def _entry_for_name(table, name, number):
    """Trong các mục cùng tên xã cũ, lấy mục có khoảng chứa tờ `so`; không mục nào chứa → mục đầu tiên của tên đó (tờ ngoài mọi
    khoảng giữ nguyên số). Tên không có trong bảng → None."""
    ds = [m for m in table.get('xa_cu') or [] if _k(m['ten']) == _k(name)]
    return next((m for m in ds if int(m['to_tu']) <= number <= int(m['to_den'])), ds[0] if ds else None)


@loi_rust.choose('xa_ngoai')
def _outside_commune(original_address, table):
    """Phần "xã / thị trấn / phường <tên>" của địa chỉ thửa mà tên không phải xã cũ nào của bảng, cũng không phải xã mới (bang
    "xa_moi") — thửa ở địa phương khác (BB 100023: "Thôn Giếng, xã Khám Lạng"). Tên gần giống một xã của bảng (OCR đọc nhầm một chữ:
    "xã Đại Hội" ↔ Đan Hội) vẫn tính là của địa bàn. Tách theo dấu phẩy / gạch. → phần đó, hoặc ''."""
    from difflib import SequenceMatcher
    biet = {_k(m['ten']) for m in table.get('xa_cu') or []} | {_k(table.get('xa_moi'))}
    biet.discard('')
    for part in re.split(r'[,;\-–]', str(original_address or '')):
        m = re.match(r'(?:xa|thi tran|phuong) (.+)$', _k(part))
        if m and not any(SequenceMatcher(None, m.group(1), b).ratio() >= 0.8 for b in biet):
            return part.strip()
    return ''


def choose_old_commune(original_address, table=None):
    """Mục xã cũ để quy đổi tờ → (mục hoặc None, lý do khi thửa ở xã ngoài địa bàn). Theo tên xã cũ trong địa chỉ thửa trên GCN; phiên
    của thôn có trong "thon_xa_cu" (An Đức → Đan Hội, 06/11/2026): địa chỉ không ghi xã cũ, hoặc chỉ ghi xã mới ("xã Cẩm Lý" — tên xã
    mới trùng tên một xã cũ) → xã cũ của thôn; địa chỉ ghi xã ngoài địa bàn → (None, lý do)."""
    table = sheet_conversion_table() if table is None else table
    if not table or not table.get('xa_cu'):
        return None, ''
    import os
    commune = _old_commune(original_address, table)
    unit = os.environ.get(UNIT_ENV)
    name = next((x for t, x in (table.get('thon_xa_cu') or {}).items() if _k(t) == _k(unit)), None) if unit else None
    default = next((m for m in table['xa_cu'] if _k(m['ten']) == _k(name)), None) if name else None
    if default is None:
        return commune, ''
    if outside := _outside_commune(original_address, table):
        return None, f'Địa chỉ thửa trên GCN ở {outside}, ngoài các xã cũ của địa bàn'
    if commune is None or _k(commune['ten']) == _k(table.get('xa_moi')):
        return default, ''
    return commune, ''

def sheet_parcel_bddc(t, u, original_address='', table=None):
    """Số hiệu tờ / thửa trên bản đồ địa chính (V/W) từ tờ / thửa ghi trên GCN (T/U) theo bảng quy đổi của địa bàn → (V, W, lý do V
    trống — '' khi tính được). W luôn bằng U (cachnhap 05/11/2026; bỏ quy tắc 02/11 "tờ đã đánh lại số thửa thì W trống"). T trống / không
    phải số → V trống.
    Có "xa_cu" (Cẩm Lý: Cẩm Lý cũ 1–129 giữ số, Vũ Xá cũ 1–47 cộng 129, Đan Hội cũ (Triệu, Bưởi) 1–74 cộng 176): chọn mục theo tên xã cũ
    trong địa chỉ thửa máy đọc trên GCN (dia_chi_goc) — phiên của thôn có xã cũ mặc định ("thon_xa_cu", dat_don_vi) theo chon_xa_cu; tờ
    nằm ngoài khoảng của xã cũ đó (GCN mẫu mới đã in số tờ mới, ví dụ 231) → giữ nguyên. Một xã cũ có thể có nhiều khoảng không giao
    nhau (Minh Đức: 1–95 cộng 230, 101–106 cộng 225, 97 giữ số): trong các mục cùng tên chỉ lấy mục có khoảng chứa tờ đang xét.
    Thửa ở xã ngoài địa bàn (phiên có xã cũ mặc định) → V trống kèm lý do. Không rõ xã cũ: mỗi tên xã cũ cho một số (sau khi đã chọn
    khoảng chứa tờ của tên đó; tờ ngoài mọi khoảng có cộng, ví dụ tờ 100) — mọi tên cho cùng một số → số đó; còn lại V trống.
    Không có "xa_cu": dùng "mac_dinh" (Việt Yên: tờ < 55 cộng 100, ngược lại giữ — quy tắc chốt 23/10/2026)."""
    t, u = str(t or '').strip(), str(u or '').strip()
    table = sheet_conversion_table() if table is None else table
    if not t.isdigit():
        return '', u, ''
    if not table:
        return '', u, 'Địa bàn chưa có bảng quy đổi tờ: điền tay V theo bản đồ địa chính'
    number = int(t)

    def by_item(m):
        sheet_from, sheet_to, offset = int(m['to_tu']), int(m['to_den']), int(m.get('cong') or 0)
        return str(number + offset) if sheet_from <= number <= sheet_to else str(number)
    if table.get('xa_cu'):
        commune, outside = choose_old_commune(original_address, table)
        if outside:
            return '', u, f'{outside}: không quy đổi tờ {t} — điền tay V nếu thửa thuộc địa bàn'
        if commune is not None:
            return by_item(_entry_for_name(table, commune['ten'], number) or commune), u, ''
        converted = {by_item(_entry_for_name(table, name, number)) for name in {_k(m['ten']) for m in table['xa_cu']}}
        if len(converted) == 1:
            return converted.pop(), u, ''
        return '', u, (f'Không rõ xã cũ trong địa chỉ thửa trên GCN để quy đổi tờ {t} (có thể là {", ".join(sorted(converted, key=int))}): '
                       'điền tay V theo bản đồ địa chính')
    for m in table.get('mac_dinh') or []:
        sheet_from, sheet_to, offset = int(m['to_tu']), int(m['to_den']), int(m.get('cong') or 0)
        if sheet_from <= number <= sheet_to:
            return str(number + offset), u, ''
        if sheet_from + offset <= number <= sheet_to + offset:
            return str(number), u, ''
    return '', u, f'Tờ {t} trên GCN ngoài bảng quy đổi tờ: điền tay V theo bản đồ địa chính'


def apply_bddc_address(row):
    """X giữ địa chỉ thửa như GCN (cachnhap 05/11/2026 — không đổi sang 2 cấp; chỉ bỏ nhãn "Địa chỉ:" và dấu câu cuối), B = mã ĐVHC cấp
    xã (ocr/dia_chi.commune_code); V/W từ T/U khi còn trống (to_thua_bddc — xã cũ lấy từ địa chỉ thửa máy đọc '_dia_chi_goc'; lý do V không
    tính được ở '_ly_do_vw'). Gọi ở Bước 4 (dòng máy đọc) và gọi lại ở Bước 5 sau khi ghép giá trị người kiểm (X/T/U có thể đã sửa).
    Dòng đơn ĐKĐĐ (ocr/don_dkdd.is_ddk_row, 05/11/2026): tờ/thửa trên đơn đã là bản đồ địa chính nên KHÔNG quy đổi — V/W trống thì
    chép đúng T/U (21/11/2026, người dùng: "nếu là đơn dkdd chúng ta sẽ ghi tờ thửa vào V · Số tờ BĐĐC và W · Số thửa BĐĐC"; trước đó
    máy để trống V/W); C tính lại từ mã xã + V + W, V/W thiếu thì T + U (don_dkdd.c_row — người kiểm sửa → C đổi theo; thiếu cả hai
    cặp → C trống)."""
    from ocr import don_dkdd
    row.setdefault('_dia_chi_goc', row.get('X') or '')
    row['X'] = dia_chi.root(row.get('X'))
    row['B'] = dia_chi.commune_code(row['X'] or row['_dia_chi_goc'])
    row['_ly_do_vw'] = ''
    if don_dkdd.is_ddk_row(row):
        if row.get('V') in ('', None) and row.get('W') in ('', None):
            row['V'], row['W'] = sheet_parcel_number(row.get('T')), sheet_parcel_number(row.get('U'))
        row['C'] = don_dkdd.c_row(row['B'], row.get('V'), row.get('W'), row.get('T'), row.get('U'))
        return row
    if row.get('V') in ('', None) and row.get('W') in ('', None):
        row['V'], row['W'], row['_ly_do_vw'] = sheet_parcel_bddc(row.get('T'), row.get('U'), row['_dia_chi_goc'])
    return row


def _j_only_year(row):
    """J có giá trị nhưng chưa phải ngày đủ: chỉ có năm sinh (GCN không ghi ngày tháng — chốt 03/11/2026) hoặc chữ người kiểm gõ tự do
    (10/11/2026)."""
    return row.get('J') not in ('', None) and not isinstance(row['J'], date)


def required_columns(row):
    """Cột bắt buộc để dòng "Đủ": GCN → C, D, I, J; dòng đơn ĐKĐĐ (không có ngày cấp) → C, I, J, T, U (05/11/2026)."""
    from ocr import don_dkdd
    return ('C', 'I', 'J', 'T', 'U') if don_dkdd.is_ddk_row(row) else ('C', 'D', 'I', 'J')


def review_reason(row):
    """Lý do dòng báo cáo cần bổ sung (tô vàng trong BIEU 01; rỗng = hoàn chỉnh): thiếu C/D/I/J (dòng đơn: C/I/J/T/U); J chỉ có năm
    hoặc chữ chưa phải ngày đủ; thiếu địa chỉ thửa (X); bộ loại đất/diện tích (Z/AA, AE/AF, AJ/AK) chỉ có một bên."""
    out = [f'Thiếu {k}' for k in required_columns(row) if row.get(k) in ('', None)]
    if row.get('_loai_ca_ho_so'):
        out.append('Đồng chủ thiếu giấy tờ: loại cả hồ sơ (THIEU_GIAY_TO_DONG_CHU)')
    if _j_only_year(row):
        out.append(f'J chỉ có năm sinh {row["J"]} (GCN không ghi ngày tháng)' if re.fullmatch(r'(18|19|20)\d\d', str(row['J']).strip())
                   else f'J chưa phải ngày đủ dd/mm/yyyy: "{row["J"]}"')
    if row.get('X') in ('', None):
        out.append('Thiếu địa chỉ thửa đất (X)')
    for a, b in LAND_TYPE_LEVEL:
        if (row.get(a) in ('', None)) != (row.get(b) in ('', None)):
            out.append(f'Chỉ có một trong hai cột {a}/{b} (loại đất / diện tích)')
    return out


def classify(row):
    """'Đủ C, D, I, J' hoặc 'Thiếu ...' — chỉ xét các cột bắt buộc (cot_bat_buoc; dòng đơn ĐKĐĐ: 'Đủ C, I, J, T, U'), giá trị rỗng (J chỉ
    có năm sinh) coi là thiếu. Mọi chuỗi "Đủ" đều bắt đầu bằng 'Đủ' (bộ lọc trang Rà soát, tong_ket)."""
    if row.get('_loai_ca_ho_so'):
        return 'Thiếu GT đồng chủ (loại cả hồ sơ)'
    column = required_columns(row)
    missing = [k for k in column if row.get(k) in ('', None) or (k == 'J' and _j_only_year(row))]
    return 'Đủ ' + ', '.join(column) if not missing else 'Thiếu ' + ', '.join(missing)
