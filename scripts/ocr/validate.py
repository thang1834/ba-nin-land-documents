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
from ocr.extract import DIA_CHI_NHAN_F, GCN_ID_F, NGAY_SINH_GCN_F, OWNER_RE, SINH_NAM_F, fold, norm_name, parse_date

# Bộ cột loại đất / diện tích trong báo cáo: chỉ một bên có giá trị → dòng tô vàng cần xem lại (chốt 23/10/2026)
CAP_LOAI_DAT = (('Z', 'AA'), ('AE', 'AF'), ('AJ', 'AK'))
# Loại đất i → cột nguồn gốc của nó (cachnhap 05/11/2026: Z → AB, AE → AG, AJ → AL)
CAP_NGUON_GOC = (('Z', 'AB'), ('AE', 'AG'), ('AJ', 'AL'))
# Mã loại đất trong danh sách chọn của mẫu BIEU 01 (TrangThaiXacThucSoGiayTo!A45:A52)
MA_LOAI_DAT_MAU = ('ONT', 'ODT', 'CLN', 'NTS', 'BHK', 'LUC', 'LUK', 'RSX')
# Nguồn gốc (AB/AG/AL) ghi đúng từng chữ như danh sách chọn (TrangThaiXacThucSoGiayTo!A20:A23): sổ đỏ / sổ hồng × đất ở (có thu tiền)
# / loại khác (không thu tiền). Không nhận ra màu bìa → theo ngày cấp: trước 10/12/2009 là sổ đỏ, từ 10/12/2009 là sổ hồng
NGAY_SO_HONG = date(2009, 12, 10)
NGUON_GOC_MAU = {
    ('do', True): 'Công nhận QSDĐ như giao đất có thu tiền sử dụng đất',
    ('do', False): 'Công nhận QSDĐ như giao đất không thu tiền sử dụng đất',
    ('hong', True): 'Nhà nước công nhận quyền sử dụng đất như Nhà nước giao đất có thu tiền sử dụng đất',
    ('hong', False): 'Nhà nước công nhận quyền sử dụng đất như Nhà nước giao đất không thu tiền sử dụng đất',
}
DAT_O = ('ONT', 'ODT')
# Mọi giá trị của danh sách chọn Nguồn gốc (A20:A32) — giá trị ngoài danh sách thì Bước 5 tính lại theo NGUON_GOC_MAU
NGUON_GOC_DANH_SACH = (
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
LY_DO_CHUYEN = ((r'chuyen\s*nhuong|nhan\s*chuyen', 'Chuyển nhượng'), (r'tang\s*cho', 'Tặng cho'), (r'thua\s*ke', 'Thừa kế'),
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


def _ngay_cap(cert):
    """Ngày cấp: ưu tiên ngày không nằm trong phần biến động và có ngữ cảnh chữ ký/địa danh."""
    cands = [c for c in cert['ngay_cap'] if c.get('value')]
    if not cands:
        return None, 'Không đọc được ngày cấp (dạng ngày…tháng…năm)'
    amend_dates = {b.get('value') for b in cert['bien_dong'] if b.get('value')}
    cands = [c for c in cands if c['value'] not in amend_dates] or cands
    best, note = _pick(cands, prefer=lambda c: ', ngày' in (c.get('ngu_canh') or '') or 'Việt Yên' in (c.get('ngu_canh') or ''))
    return best, note


def _pick_serial(cert, ma_ho_so):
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
    return best, (note + '; ' if note else '') + f'Số phát hành đọc được "{best.get("value")}" KHÁC mã hồ sơ "{ma_ho_so}"'


def _pick_so_vao_so(cert):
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
def _ten_cut(a, b):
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
def la_cccd(v):
    """Số CCCD / định danh 12 chữ số."""
    return bool(re.fullmatch(r'\d{12}', str(v or '').strip()))


# Ô I của người đã chết (22/11/2026, người dùng: "cột I … cho phép điền cccd hoặc select Chết"): chữ ghi thay số định danh, vào báo cáo
# như đã ghi; I đã có giá trị nên dòng không thiếu I, BC / BD / BE để trống (không phải CCCD 12 số)
I_CHET = 'Chết'

# Nhãn lỗi chuẩn (skill OCR Việt Yên, 16/12/2026): gắn kèm issue tự do ở '_nhan_loi' để thống kê/lọc
NHAN_LOI = ('THIEU_GIAY_TO_DONG_CHU', 'THUA_KE_CAN_XAC_MINH', 'CHUYEN_NHUONG_MOT_PHAN', 'MA_KHONG_KHOP', 'CHENH_THUA', 'THIEU_GT')
_MAU_NHAN_LOI = (('CHUYEN_NHUONG_MOT_PHAN', 'chuyển quyền MỘT PHẦN'), ('MA_KHONG_KHOP', 'KHÁC mã hồ sơ'),
                 ('CHENH_THUA', 'bộ thửa/tờ/diện tích'), ('THIEU_GT', 'Không có GT hợp lệ'))


def gan_nhan_loi(row):
    """Nhãn lỗi chuẩn của một dòng từ cờ hồ sơ + issue tự do → row['_nhan_loi'] (không trùng, giữ thứ tự NHAN_LOI)."""
    co = set(row.get('_nhan_loi') or [])
    if row.get('_loai_ca_ho_so'):
        co.add('THIEU_GIAY_TO_DONG_CHU')
    noi = '\n'.join(row.get('_issues') or [])
    co |= {nhan for nhan, mau in _MAU_NHAN_LOI if mau in noi}
    nhan = [n for n in NHAN_LOI if n in co]
    if nhan:
        row['_nhan_loi'] = nhan
    return nhan


@loi_rust.choose('la_cmnd')
def la_cmnd(v):
    """Số CMND 9 chữ số."""
    return bool(re.fullmatch(r'\d{9}', str(v or '').strip()))


def ngay(v):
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
def so_to_thua(v):
    """T/U theo GCN (cachnhap 05/11/2026): chỉ nhận số ("70", "02", "152a"); "—", "0", "00", "Triệu", "Thôn Bưởi"… → ''."""
    s = str(v or '').strip()
    m = re.fullmatch(r'(\d{1,5})([a-zA-Z]?)', s)
    return s if m and int(m.group(1)) else ''


@loi_rust.choose('chuan_so_vao_so')
def chuan_so_vao_so(v):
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


def nguon_goc(ma, ngay_cap, la_don=False):
    """Nguồn gốc của một loại đất (AB/AG/AL, cachnhap 05/11/2026): sổ đỏ (cấp trước 10/12/2009) / sổ hồng (từ 10/12/2009) × đất ở
    (ONT, ODT: có thu tiền) / loại khác (không thu tiền) — chữ đúng như danh sách chọn. Không nhận được màu bìa từ ảnh nên dùng ngày cấp.
    la_don (dòng đơn ĐKĐĐ chưa có GCN, không có ngày cấp — 21/11/2026, người dùng: "đối với đơn dkdd thì mặc định chọn nguồn gốc theo
    quy tắc" sổ hồng): luôn theo sổ hồng. Không có loại đất, hoặc GCN không có ngày cấp → ''."""
    ma, d = str(ma or '').strip().upper(), ngay(ngay_cap)
    if not ma or (d is None and not la_don):
        return ''
    return NGUON_GOC_MAU[('hong' if la_don or d >= NGAY_SO_HONG else 'do', ma in DAT_O)]


def ap_dung_nguon_goc(row, giu_trong_danh_sach=False):
    """Điền AB/AG/AL theo Z/AE/AJ và ngày cấp D. giu_trong_danh_sach (Bước 5, sau rà soát): giữ ô người kiểm đã chọn đúng danh sách,
    chỉ tính lại ô trống / ngoài danh sách (bảng rà soát cũ ghi nguyên văn GCN). → [(cột, cũ, mới)] đã đổi."""
    from ocr.don_dkdd import la_dong_ddk                       # nhập muộn: don_dkdd nhập module này
    doi, la_don = [], la_dong_ddk(row)
    trong_ds = {unicodedata.normalize('NFC', x) for x in NGUON_GOC_DANH_SACH}
    for z, ng in CAP_NGUON_GOC:
        cu = str(row.get(ng) or '').strip()
        if giu_trong_danh_sach and (unicodedata.normalize('NFC', cu) in trong_ds or not str(row.get(z) or '').strip()):
            continue
        moi = nguon_goc(row.get(z), row.get('D'), la_don)
        if moi != cu and (moi or not giu_trong_danh_sach):
            row[ng] = moi
            doi.append((ng, cu, moi))
    return doi


def cot_giay_to(row):
    """BB = '1' khi AZ có số CMND; BE = '2' khi I là CCCD 12 số (cachnhap 05/11/2026). BC/BD là công thức của mẫu, chỉ giữ khi I là
    CCCD 12 số (excel_report)."""
    return {'BB': '1' if str(row.get('AZ') or '').strip() else '', 'BE': '2' if la_cccd(row.get('I')) else ''}


def _ly_do_chuyen(noi_dung):
    """Lý do chuyển quyền theo từ khóa chuyển quyền CUỐI CÙNG của dòng biến động."""
    f = fold(noi_dung or '')
    kw = list(TRANSFER_RE.finditer(f))
    if not kw:
        return ''
    tu = f[kw[-1].start():kw[-1].end()]
    return next((nhan for rx, nhan in LY_DO_CHUYEN if re.search(rx, tu)), '')


# Người nhận đứng TRƯỚC từ khóa chuyển quyền khi câu viết dạng "nhận …" (GCN bìa đỏ cũ, xác nhận của UBND / văn phòng đăng ký): "… nay
# thuộc quyền sử dụng của ông A và bà B … do nhận chuyển nhượng quyền sử dụng đất của hộ ông C" (C là chủ cũ), "Chuyển QSD đất từ hộ bà X
# thành QSD đất của riêng ông Y và bà X; do nhận thỏa thuận phân chia QSD đất chung của hộ gia đình" — người nhận là các tên sau "thuộc
# quyền sử dụng của" / "thành" cuối cùng trước chữ "nhận" ("thành phố", "thành viên" không tính)
NHAN_F = re.compile(r'(?<![a-z])nhan\s*(?:thoa\s*thuan\s*)?(?:chuyen\s*nhuong|tang\s*cho|thua\s*ke|chuyen\s*quyen|phan\s*chia)')
TRUOC_NGUOI_NHAN_F = re.compile(r'thuoc\s*quyen\s*su\s*dung\s*cua|(?<![a-z])thanh(?![a-z])(?!\s*(?:pho|vien|lap)(?![a-z]))')
# Dạng thường gặp "<chuyển quyền> … cho <người nhận>": "Chuyển nhượng QSD đất cho ông …", "Tặng cho quyền sử dụng đất cho bà …", "Để thừa
# kế quyền sử dụng đất cho ông …", "… thành tài sản riêng của ông …" — người nhận là các tên từ cụm CUỐI CÙNG trở đi (một mốc có thể gom
# cả lần chuyển quyền trước do bản chép hai cột lẫn dòng)
CHO_F = re.compile(r'tang\s*cho|(?:thua\s*ke|chuyen\s*nhuong|chuyen\s*quyen|phan\s*chia)[^.;|]{0,60}?(?<![a-z])cho(?![a-z])'
                   r'|tai\s*san\s*rieng\s*cua')
# Chuyển quyền MỘT PHẦN thửa ("Giảm diện tích 845,2 m2 do chuyển nhượng thửa 11 … cho ông D …. Diện tích còn lại của hộ ông B là …"):
# chủ ở trang cấp vẫn là chủ của phần còn lại trên giấy này → không đổi người của dòng
MOT_PHAN_F = re.compile(r'giam\s*dien\s*tich|(?:dien\s*tich|phan)\s*con\s*lai|mot\s*phan')


def _bo_o_chu_ky(nd):
    """Dòng biến động chép từ bảng hai cột "Nội dung thay đổi | Xác nhận của cơ quan": ô cột phải (khối chữ ký — chức danh, tên người ký
    viết HOA, ngày; ô trống) chen giữa câu: "… cho bà Nguyễn Thị | PHÓ GIÁM ĐỐC | Hà, sinh năm …", "… do nhận | NGUYỄN VĂN A | phân chia
    …", "… thôn | GIÁM ĐỐC 1988, số CCCD …". Thay ô không có chữ thường (không kể dấu "[không đọc được]" của máy), các chữ HOA đứng đầu
    ô (từ 2 chữ) và dấu | bằng dấu cách — GIỮ NGUYÊN ĐỘ DÀI — để tên, câu chuyển quyền và địa chỉ liền mạch."""
    o = nd.split('|')
    for i in range(1, len(o)):
        chu = o[i].split()
        n = next((j for j, w in enumerate(chu) if not (w.isalpha() and w.isupper() and len(w) > 1)), len(chu))
        if not any(c.islower() for c in o[i].replace('[không đọc được]', '')):
            o[i] = ' ' * len(o[i])
        elif n >= 2:                      # "PHÓ GIÁM ĐỐC Đỗ Thị …": bỏ phần chữ HOA đầu ô
            het = re.match(r'\s*' + r'\s+'.join(map(re.escape, chu[:n])), o[i]).end()
            o[i] = ' ' * het + o[i][het:]
    return ' '.join(o)


def _nguoi_nhan(cert):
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
        nd = _bo_o_chu_ky(ev.get('noi_dung', '') or '')
        fnd = fold(nd)
        if not (ev.get('ten') and TRANSFER_RE.search(fnd)):
            continue
        if MOT_PHAN_F.search(fnd):
            return [], True
        ten = list(OWNER_RE.finditer(nd))
        nh, cho = list(NHAN_F.finditer(fnd)), list(CHO_F.finditer(fnd))
        if nh and not any(m.start() >= nh[-1].end() for m in cho):
            dau = max((m.end() for m in TRUOC_NGUOI_NHAN_F.finditer(fnd, 0, nh[-1].start())), default=0)
            ms = [m for m in ten if dau <= m.start() < nh[-1].start()]
            if not ms:                    # tên sau chữ "nhận … của" là chủ cũ: không đoán người nhận
                return [], False
        else:
            ms = [m for m in ten if cho and m.start() >= cho[-1].start()]
        names = list(dict.fromkeys([re.sub(r'\s+', ' ', m.group(2)) for m in ms])) or list(dict.fromkeys(ev.get('ten_cuoi') or ev['ten']))
        vt = {norm_name(re.sub(r'\s+', ' ', m.group(2))): m for m in ms or ten}     # lần nhắc cuối của mỗi tên
        so_ev = ev.get('so_giay_to') or []
        dcs = [(m.start(1), re.sub(r'\s+', ' ', nd[m.start(1):m.end(1)]).strip(' ,.')) for m in DIA_CHI_NHAN_F.finditer(fnd)]
        ly_do = _ly_do_chuyen(nd)
        out = []
        for i, n in enumerate(names):
            cung = [o for o in cert['chu'] if o.get('trong_bien_dong') and norm_name(o['value']) == norm_name(n)]
            o = max(reversed(cung), key=lambda o: bool(o.get('so_giay_to')) + bool(o.get('sinh_nam')), default=None)
            m = vt.get(norm_name(n))
            p, tien_to = (m.start(), m.group(1)) if m else (0, '')
            nguoi = dict(o) if o else {'value': n, 'src': ev.get('src')}
            if tien_to or not o:
                nguoi.update(tien_to=tien_to, la_ho=tien_to.lower().startswith('h'))
            if m:                         # năm sinh / ngày sinh / số giấy tờ ngay sau tên, tới người kế tiếp (như extract._owners_from)
                sau = fnd[m.end():min([m.end() + 200] + [x.start() for x in ten if x.start() > m.start()])]
                doc = {'sinh_nam': (x := SINH_NAM_F.search(sau)) and x.group(1),
                       'ngay_sinh': (x := NGAY_SINH_GCN_F.search(sau)) and parse_date(x.group(1)),
                       'so_giay_to': (x := GCN_ID_F.search(sau)) and re.sub(r'\s', '', x.group(1))}
                nguoi.update({k: v for k, v in doc.items() if v and not nguoi.get(k) and not (k == 'so_giay_to' and nguoi.get('so_giay_to_dinh_chinh'))})
            if not (nguoi.get('so_giay_to_dinh_chinh') or nguoi.get('so_giay_to')) and len(names) == len(so_ev):
                nguoi['so_giay_to'] = so_ev[i]
            nguoi['dia_chi'] = next((d for s, d in dcs if s > p), dcs[-1][1] if dcs else '')
            nguoi['ly_do'] = ly_do
            out.append(nguoi)
        return out, False
    return [], False


def _chu_hien_tai(nhan, chu_goc):
    """GCN có chuyển quyền (10/11/2026): người nhận ở lần chuyển quyền cuối là chủ sử dụng pháp lý hiện tại → người của dòng (H–N) thay
    chủ ở trang cấp. → (người của dòng, chủ cũ không lập dòng). Người nhận cũng là một chủ ở trang cấp (cùng tên, kể cả tên trước đính
    chính — hộ phân chia cho chủ hộ, tài sản chung thành riêng): giữ thông tin trang cấp (tên đã đính chính, số giấy tờ, năm sinh, địa
    chỉ — in rõ hơn), phần trang cấp không ghi lấy ở dòng biến động; danh xưng / hộ hay cá nhân theo dòng biến động (M/N theo người nhận)."""
    out, da_nhan = [], set()
    for x in nhan:
        goc = next((o for o in chu_goc if norm_name(x['value']) in {norm_name(o['value']), norm_name(o.get('ten_goc'))}), None)
        if goc is not None:
            da_nhan.add(id(goc))
            x = {**x, **{k: v for k, v in goc.items() if v not in ('', None) and k not in ('tien_to', 'la_ho', 'ho_gia_dinh')}}
        out.append(x)
    return out, [o for o in chu_goc if id(o) not in da_nhan]


def _gioi_tinh_gcn(tien_to):
    """Giới tính theo danh xưng trên GCN ("Ông"/"Bà", "Hộ ông"/"Hộ bà"); "Hộ ông (bà)" hay không rõ → ''."""
    f = fold(tien_to or '')
    co_ong, co_ba = bool(re.search(r'\bong\b', f)), bool(re.search(r'\bba\b', f))
    return 'Nam' if co_ong and not co_ba else 'Nữ' if co_ba and not co_ong else ''


def _loai_dat_thua(parcel, mds, nguon_goc_gcn, thoi_han):
    """Tối đa 3 loại đất của một thửa ({'ds': [md…], 'du': phần thừa, 'Z', 'AA', 'AE', 'AF', 'AJ', 'AK'}). Bảng thửa ghi theo dòng (mẫu
    2009 nhiều thửa: 'muc_dich' của thửa; bảng mẫu 2003: 'muc_dich_ds' các loại của thửa) → theo đúng thửa; còn lại dùng loại đất chung
    của GCN (mẫu 2024 "Loại đất: A 300,0; B 256,1; C 20,0"). Loại 1 thiếu diện tích riêng thì lấy diện tích thửa."""
    out = {'ds': list(mds), 'du': [], 'AB_gcn': nguon_goc_gcn, '_thoi_han': thoi_han}
    if parcel and parcel.get('muc_dich_ds'):
        out['ds'] = list(parcel['muc_dich_ds'])
    elif parcel and parcel.get('muc_dich'):
        out['ds'] = [dict(parcel['muc_dich'], dien_tich=None)]
        out['AB_gcn'] = (parcel.get('nguon_goc') or {}).get('value') or nguon_goc_gcn
        out['_thoi_han'] = (parcel.get('thoi_han') or {}).get('value') or thoi_han
    out['ds'], out['du'] = out['ds'][:3], out['ds'][3:]
    for i, (z, a) in enumerate(CAP_LOAI_DAT):
        md = out['ds'][i] if i < len(out['ds']) else None
        out[z] = (md.get('ma') or '') if md else ''
        if md and md.get('dien_tich') is not None:
            out[a] = md['dien_tich']
        elif i == 0 and parcel and parcel['dien_tich']['value'] not in ('', None):
            out[a] = parcel['dien_tich']['value']
        else:
            out[a] = ''
    return out


def _ghi_loai_dat(r, ld):
    """Ghi chú + nguồn ô cho Z/AE/AJ: mã quy đổi từ ký hiệu cũ (T → ONT, Vườn → CLN…) → ô tô vàng + ghi chú; chưa có mã → ghi chú;
    mã ngoài danh sách chọn của mẫu → ghi chú; thửa hơn 3 loại đất → ghi chú phần còn lại."""
    for (col, _), md in zip(CAP_LOAI_DAT, ld['ds']):
        if md.get('quy_doi'):
            r['_fields_src'][col] = dict(md.get('src') or {}, conf=0)
            r['_issues'].append(f'Cột {col} = {md["ma"]} quy đổi từ ký hiệu cũ "{md["raw"]}" trên GCN — xem lại mã loại đất')
        elif not md.get('ma'):
            r['_issues'].append(f'Mục đích sử dụng ghi "{md["raw"]}": chưa có mã tương ứng, điền {col} theo quy định hiện hành')
        if md.get('ma') and md['ma'] not in MA_LOAI_DAT_MAU:
            r['_issues'].append(f'Cột {col} = {md["ma"]} không có trong danh sách chọn của mẫu ({", ".join(MA_LOAI_DAT_MAU)}): xem lại')
    if ld.get('du'):
        r['_issues'].append(f'Thửa ghi {len(ld["du"]) + 3} loại đất; báo cáo chỉ có 3 cột loại đất, phần còn lại: '
                            + '; '.join(f'{m["raw"]} {m.get("dien_tich") or ""}'.strip() for m in ld['du']))


def _phap_nhan(owners):
    """M theo GCN gốc (cachnhap 05/11/2026, kể cả GCN đã chuyển quyền): dòng tên chủ ghi "Hộ ông", "Hộ bà", "Hộ ông (bà)" hoặc "Hộ gia
    đình: Ông/Bà …" → Hộ gia đình; không phải hộ: 1 người → Cá nhân, từ 2 người → Vợ chồng. Không có chủ → ''."""
    if not owners:
        return ''
    if any(o.get('la_ho') or o.get('ho_gia_dinh') for o in owners):
        return 'Hộ gia đình'
    return 'Cá nhân' if len(owners) == 1 else 'Vợ chồng'


def _vai_tro(pn, owners, i, k):
    """N (cachnhap 05/11/2026): Hộ gia đình — người đứng sau "Hộ ông/Hộ bà" (không có thì người đầu) là Chủ hộ, người kế là Vợ (Nữ) /
    Chồng (Nam), từ người thứ 3 là Thành viên; Cá nhân → Cá nhân; Vợ chồng → Chồng (Nam) / Vợ (Nữ). Giới tính trống → ''."""
    vo_chong = {'Nam': 'Chồng', 'Nữ': 'Vợ'}.get(k, '')
    if pn == 'Cá nhân':
        return 'Cá nhân'
    if pn == 'Vợ chồng':
        return vo_chong
    if pn == 'Hộ gia đình':
        chu = next((j for j, o in enumerate(owners) if o.get('la_ho')), 0)
        if i == chu:
            return 'Chủ hộ'
        return vo_chong if [j for j in range(len(owners)) if j != chu].index(i) == 0 else 'Thành viên'
    return ''


def _ten_y_het(a, b):
    """Hai tên giống hệt kể cả dấu (NFC, không phân biệt hoa thường, gộp khoảng trắng)."""
    def k(x):
        return ' '.join(unicodedata.normalize('NFC', str(x or '')).casefold().split())
    return k(a) == k(b)


def _chu_goc(cert, issues):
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
        cu, moi = norm_name(dc.get('cu')), norm_name(dc.get('moi'))
        if not moi or any(_ten_y_het(o['value'], dc['moi']) for o in out):
            continue                      # so CÓ dấu: đính chính chỉ đổi dấu ("Thủy" → "Thúy") vẫn áp
        dich = ([o for o in out if cu and norm_name(o['value']) == cu]
                or [o for o in out if cu and (norm_name(o['value']).endswith(' ' + cu) or cu.endswith(' ' + norm_name(o['value'])))]
                or [o for o in out if _names_close(o['value'], dc['moi'])]
                or [o for o in out if norm_name(o['value']).split()[-1:] == moi.split()[-1:]])
        if len(dich) == 1:
            o = dich[0]
            issues.append(f'Đính chính tên ở trang Những thay đổi: "{o["value"]}" → "{dc["moi"]}" (cột H lấy tên đã đính chính)')
            o['ten_goc'], o['value'] = o['value'], dc['moi']
            if dc.get('src'):
                o['src'] = dc['src']
        else:
            issues.append(f'Biến động đính chính tên thành "{dc["moi"]}"' + (f' (tên cũ "{dc["cu"]}")' if dc.get('cu') else '')
                          + ': không xác định được chủ nào trên GCN — xem ảnh, sửa H')
    return out


def _ghep_gt(owners, gt_persons):
    """Thẻ GT của từng chủ trên GCN: cùng tên (kể cả tên trước đính chính), hoặc cùng số giấy tờ (CCCD 12 số / CMND 9 số = 9 số cuối
    CCCD), hoặc tên gần giống (OCR sai một chữ). Mỗi thẻ dùng một lần. → ({id(chủ): (thẻ, cách khớp)}, [thẻ không khớp chủ nào])."""
    con, out = list(gt_persons), {}
    for o in owners:
        ten = {norm_name(o['value']), norm_name(o.get('ten_goc'))} - {''}
        so = {n for n in (str(o.get('so_giay_to') or ''), str(o.get('so_giay_to_dinh_chinh') or '')) if n}
        cach, p = 'tên', next((p for p in con if norm_name(p['ho_ten']['value']) in ten), None)
        if p is None:
            cach, p = 'số giấy tờ', next((p for p in con if (n := str(p.get('so_dinh_danh') or ''))
                                          and (n in so or (len(n) == 12 and n[-9:] in so))), None)
        if p is None:
            cach, p = 'tên gần giống', next((p for p in con if any(_names_close(t, p['ho_ten']['value']) for t in ten)), None)
        if p is not None:
            con.remove(p)
            out[id(o)] = (p, cach)
    return out, con


def _the_gt(p):
    """Mô tả ngắn một thẻ GT cho ghi chú: tên, số, ngày sinh."""
    ns = p['ngay_sinh']['value']
    return ', '.join(str(x) for x in (p['ho_ten']['value'], p.get('so_dinh_danh'),
                                       ns.strftime('%d/%m/%Y') if isinstance(ns, date) else p['ngay_sinh'].get('raw')) if x) or '(không đọc được)'


REL_GT_NGUOI_KHAC = 'Trên GCN; thẻ GT là người sử dụng hiện tại (O/P/Q)'


def _nguoi_sd_hien_tai(p):
    """O/P/Q từ thẻ GT của người khác (không phải chủ trên GCN): O tên trên thẻ viết hoa chữ đầu, P số định danh, Q địa chỉ thường trú
    đổi sang 2 cấp mới (dia_chi.hai_cap; không đổi được → nguyên văn + 'ly_do_q'). Không có thẻ → trống."""
    if p is None:
        return {'O': '', 'P': '', 'Q': '', 'ly_do_q': ''}
    ten = ' '.join(w[:1].upper() + w[1:].lower() for w in str(p['ho_ten']['value'] or '').split())
    tt = p['thuong_tru']['value'] or ''
    q = dia_chi.hai_cap(tt) if tt else {'X': '', 'ok': False, 'ly_do': 'thẻ GT không ghi / không đọc được nơi thường trú'}
    return {'O': ten, 'P': str(p.get('so_dinh_danh') or ''), 'Q': q['X'], 'ly_do_q': '' if q['ok'] else q['ly_do']}


def _cmnd_gcn(o, owners_amend):
    """AZ: số CMND (9 số) ghi trên GCN của chủ này — trang cấp, số đính chính, hoặc người cùng tên trong phần Những thay đổi."""
    cung = [x for x in owners_amend if norm_name(x['value']) in {norm_name(o['value']), norm_name(o.get('ten_goc'))}]
    for x in [o] + cung:
        for n in (x.get('so_giay_to'), x.get('so_giay_to_dinh_chinh')):
            if la_cmnd(n):
                return str(n)
    return ''


def build_rows(ma_ho_so, gt_persons, gt_orphans, cert, files):
    """→ (rows, issues) cho một hồ sơ. rows là dict theo cột báo cáo (chữ cột Excel).
    Quy tắc cột theo cachnhap.txt (05/11/2026): mỗi người có tên trên GCN (trang cấp, tên đã đính chính) một dòng × mỗi thửa; GCN có
    chuyển quyền → người của dòng là người nhận ở lần chuyển quyền cuối, chủ cũ không lập dòng, O/P/Q/R để trống (10/11/2026). Thẻ GT
    chỉ dùng cho I/J khi cùng người với H; không chuyển quyền và không thẻ nào khớp chủ → O/P/Q theo thẻ (14/11/2026)."""
    # Lỗi trang + thiếu thửa từ extract; hai thông báo số phát hành/ngày cấp sẽ do hàm chọn ứng viên bên dưới ghi
    issues = [i for i in (cert.get('issues', []) if cert else [])
              if not i.startswith(('Không đọc được số phát hành', 'Không đọc được ngày cấp'))]
    gcn_file = ', '.join(files.get('GCN', []))
    gt_file = ', '.join(files.get('GT', []))

    serial = ngay_cap = sv = None
    so_vao_so = ''
    parcels = []
    owners_amend = []
    dia_chi_thua = thoi_han = nguon_goc_gcn = ''
    mds = []
    if cert:
        serial, n1 = _pick_serial(cert, ma_ho_so)
        ngay_cap, n2 = _ngay_cap(cert)
        sv, n3 = _pick_so_vao_so(cert)
        so_vao_so = chuan_so_vao_so(sv['value']) if sv else ''
        for n in (n1, n2, n3):
            if n:
                issues.append(n)
        parcels = cert['thua']
        owners_amend = [o for o in cert['chu'] if o.get('trong_bien_dong')]
        dc, _ = _pick(cert['dia_chi_thua'], prefer=lambda c: not c.get('suy_ra'))   # dòng "Địa chỉ thửa đất" thật đi trước
        dia_chi_thua = dc['value'] if dc else ''
        if dc and dc.get('suy_ra'):
            issues.append(f'Địa chỉ thửa suy ra từ dòng thôn in rời trên GCN mẫu 2003 ("{dc["value"]}"): xem lại ảnh')
        # Mẫu 2024 ghi "Loại đất: <loại 1> <DT1>; <loại 2> <DT2>; <loại 3> <DT3>" → Z/AA, AE/AF, AJ/AK
        md_list = [m for m in cert['muc_dich'] if m.get('dien_tich') is not None]
        n4 = ''
        if md_list:
            mds = md_list
        else:
            md, n4 = _pick(cert['muc_dich'], prefer=lambda c: bool(c.get('ma')))   # ưu tiên dòng đã ra mã (LUA, ODT...)
            mds = [md] if md else []
        th, _ = _pick(cert['thoi_han'])
        thoi_han = th['value'] if th else ''
        ng, _ = _pick(cert['nguon_goc'])
        nguon_goc_gcn = ng['value'] if ng else ''
        if n4:
            issues.append('Mục đích sử dụng: ' + n4)
        if cert['bien_dong']:
            issues.append('Có ' + str(len(cert['bien_dong'])) + ' dòng biến động/đính chính: ' +
                          ' | '.join(f"{b.get('value') or b.get('raw')}: {b.get('noi_dung', '')[:120]}" for b in cert['bien_dong']))
        if len(cert['thua']) > 1:
            issues.append(f'GCN có {len(cert["thua"])} bộ thửa/tờ/diện tích đọc được (nhiều thửa hoặc thửa lịch sử): kiểm tra')
    else:
        issues.append('Không có file GCN hợp lệ trong hồ sơ')
    if not gt_persons:
        issues.append('Không có GT hợp lệ hoặc không đọc được thẻ nào')

    owners = _chu_goc(cert, issues)
    # Cùng tên ở mục cấp lần đầu và mục biến động: số khác nhau thì cảnh báo (dùng số trang cấp)
    goc_theo_ten = {norm_name(o.get('ten_goc') or o['value']): o for o in owners}
    for o in owners_amend:
        base = goc_theo_ten.get(norm_name(o['value']))
        if base is not None and o.get('so_giay_to') and base.get('so_giay_to') \
                and o['so_giay_to'] != base['so_giay_to'] and o['so_giay_to'] != base.get('so_giay_to_dinh_chinh'):
            issues.append(f'"{o["value"]}": số giấy tờ ở phần biến động ({o["so_giay_to"]}) khác trang cấp ({base["so_giay_to"]}); dùng trang cấp, xem ảnh')

    # Trang Những thay đổi có chuyển quyền (chuyển nhượng, tặng cho, thừa kế, phân chia…): người nhận ở lần cuối là chủ sử dụng pháp lý
    # hiện tại → người của dòng (H–N) thay chủ ở trang cấp, chủ cũ không lập dòng; O/P/Q/R ("người sử dụng hiện tại không phải chủ pháp
    # lý" của mẫu) máy không điền (người dùng chốt 10/11/2026; từ 05/11 đến 09/11/2026 chủ ở trang cấp giữ H, người nhận ở O/P/Q/R)
    nhan, mot_phan = _nguoi_nhan(cert)
    chu_cu = []
    if mot_phan:
        issues.append('Trang Những thay đổi ghi chuyển quyền MỘT PHẦN thửa (giảm diện tích / phần còn lại): H–N giữ chủ ở trang cấp — xác '
                      'minh chủ sử dụng và diện tích còn lại')
    if nhan:
        owners, chu_cu = _chu_hien_tai(nhan, owners)
        issues.append(f'GCN có chuyển quyền ({nhan[0]["ly_do"]}): H–N ghi người nhận ở lần thay đổi cuối'
                      + (f'; chủ cũ không lập dòng: {", ".join(o["value"] for o in chu_cu)}' if chu_cu else ''))
    gt_cua, gt_con = _ghep_gt(owners, gt_persons)
    the_cu, gt_con = _ghep_gt(chu_cu, gt_con)
    if the_cu:
        issues.append('Thẻ GT của chủ cũ (đã chuyển quyền, không lập dòng): ' + '; '.join(_the_gt(p) for p, _ in the_cu.values()))
    # GT là giấy tờ của người khác (người dùng chốt 14/11/2026): GCN không có chuyển quyền và không thẻ nào khớp chủ trên GCN → H–N vẫn
    # theo GCN, O/P/Q là người trên thẻ (người sử dụng hiện tại). Nhiều chủ / nhiều thẻ ghép theo thứ tự (chủ thứ nhất ↔ thẻ thứ nhất…):
    # thẻ thừa chỉ ghi chú, chủ thừa để trống O/P/Q. Có thẻ khớp chủ thì thẻ lạ chỉ ghi chú như cũ
    so_chu = [(str(n), o['value']) for o in owners for n in (o.get('so_giay_to'), o.get('so_giay_to_dinh_chinh')) if n]

    def goi_y(p):                         # số lệch đúng 1 chữ số với số của một chủ: OCR có thể sai 1 số ở một phía — chỉ gợi ý
        n = str(p.get('so_dinh_danh') or '')
        gan = [f'{ten} ({s})' for s, ten in so_chu if n and len(s) == len(n) and sum(a != b for a, b in zip(s, n)) == 1]
        cut = [o['value'] for o in owners if _ten_cut(o['value'], p['ho_ten']['value'])]
        return ((f' — số gần giống chủ GCN {", ".join(gan)}: lệch 1 chữ số, xem ảnh' if gan else '')
                + (f' — tên thẻ trùng phần đầu tên chủ GCN máy đọc là "{", ".join(cut)}" (tên GCN có thể đọc cụt / thừa chữ): có thể '
                   'cùng người, xem ảnh và sửa H' if cut else '')
                + ('' if norm_name(p['ho_ten']['value']) else ' — thẻ không đọc được họ tên: không rõ có phải chủ trên GCN, xem ảnh'))
    # Tên chủ GCN đọc cụt / thừa chữ ("Nguyễn Hữu" ↔ thẻ "Nguyễn Hữu Chào"): không đủ căn cứ coi thẻ là người khác → cả hồ sơ không điền
    # O/P/Q. Thẻ không đọc được họ tên (CMND cũ — không ghép được theo tên chưa chắc là người khác; điền thì ra P/Q mà O trống): riêng
    # thẻ đó không ghép vào O/P/Q, chỉ ghi chú; thẻ có tên trong cùng hồ sơ vẫn ghép theo thứ tự
    nghi_cung_nguoi = any(_ten_cut(o['value'], p['ho_ten']['value']) for o in owners for p in gt_con)
    co_ten = [p for p in gt_con if norm_name(p['ho_ten']['value'])]
    sd_hien_tai = {}
    if owners and co_ten and not gt_cua and not nhan and not mot_phan and not nghi_cung_nguoi:
        sd_hien_tai = {id(o): p for o, p in zip(owners, co_ten)}
        da_ghep = co_ten[:len(owners)]
        issues.append('GT là giấy tờ của người khác, GCN không có chuyển quyền: O/P/Q ghi người trên thẻ GT (người sử dụng hiện tại): '
                      + '; '.join(_the_gt(p) + goi_y(p) for p in da_ghep))
        gt_con = [p for p in gt_con if not any(p is x for x in da_ghep)]
    if gt_con and owners:                 # không đọc được chủ nào trên GCN: thẻ GT thành dòng riêng (bên dưới), không ghi chú này
        issues.append('Thẻ GT không khớp người nào trên GCN (không lập dòng): ' + '; '.join(_the_gt(p) + goi_y(p) for p in gt_con))
    for o in gt_orphans:
        issues.append('Thẻ GT không đọc được số định danh (không lập dòng)'
                      + (f': {o.get("file", "")} trang {o.get("page", "")}' if isinstance(o, dict) and o.get('file') else ''))
    if owners_amend and not nhan and not mot_phan:
        issues.append('Phần Những thay đổi có tên người nhưng không nhận ra chuyển quyền: xác minh chủ sử dụng hiện tại (H)')

    pn = _phap_nhan(owners)
    if owners:
        nguoi = [(o, *gt_cua.get(id(o), (None, ''))) for o in owners]
    elif gt_persons:
        nguoi = [(None, p, 'chỉ GT') for p in gt_persons]
    else:
        nguoi = [(None, None, '')]
    dc_chung = next((o['dia_chi'] for o in owners if o.get('dia_chi')), '')
    rows = []
    targets = parcels or [None]
    for i, (o, gt, cach) in enumerate(nguoi):
        sd = sd_hien_tai.get(id(o)) if o is not None else None
        opq = _nguoi_sd_hien_tai(sd)
        if sd is not None:
            rel = REL_GT_NGUOI_KHAC
        elif o is not None:
            rel = {'tên': 'Chủ trên GCN', 'số giấy tờ': 'Chủ trên GCN (khớp theo số giấy tờ, tên GCN đọc khác)',
                   'tên gần giống': f'Chủ trên GCN (tên GCN đọc là "{o["value"]}", gần giống thẻ — xem ảnh)'}.get(cach, 'Trên GCN, thiếu GT')
        else:
            rel = 'Không đọc được tên chủ trên GCN, chỉ có GT' if gt else 'Không đọc được người nào'
        so_gcn = (o.get('so_giay_to_dinh_chinh') or o.get('so_giay_to') or '') if o else ''
        so_gt = str(gt.get('so_dinh_danh') or '') if gt and o else ''
        ns_gt = gt['ngay_sinh']['value'] if gt and o else None
        k_gcn = _gioi_tinh_gcn(o.get('tien_to')) if o else ''
        k = k_gcn or (gt['gioi_tinh']['value'] if gt and o else '') or ''
        l_ = (o.get('dia_chi') or dc_chung) if o else ''
        l_gt = not l_ and gt is not None and o is not None and bool(gt['thuong_tru']['value'])
        if l_gt:
            l_ = gt['thuong_tru']['value']
        for parcel in targets:
            ld = _loai_dat_thua(parcel, mds, nguon_goc_gcn, thoi_han)
            t_raw = parcel['so_to']['value'] if parcel else ''
            u_raw = parcel['so_thua']['value'] if parcel else ''
            r = {
                'B': None, 'C': serial['value'] if serial else '',
                'D': ngay_cap['value'] if ngay_cap and isinstance(ngay_cap['value'], date) else '',
                'E': so_vao_so,
                'H': o['value'] if o else '',
                # I/J (cachnhap 05/11/2026, thay quyết định 03/11): thẻ GT cùng người với H → CCCD 12 số / ngày sinh trên GT; không
                # có → số giấy tờ / năm sinh (ngày sinh nếu in đủ) trên GCN; không có → trống
                'I': so_gt if la_cccd(so_gt) else so_gcn,
                'J': ns_gt if isinstance(ns_gt, date) else ((o.get('ngay_sinh') or o.get('sinh_nam') or '') if o else ''),
                'K': k, 'L': l_,
                'M': pn, 'N': _vai_tro(pn, owners, i, k) if o else '',
                'O': opq['O'], 'P': opq['P'], 'Q': opq['Q'], 'R': '',
                'T': so_to_thua(t_raw), 'U': so_to_thua(u_raw),
                'X': dia_chi_thua,
                'Z': ld['Z'], 'AA': ld['AA'], 'AB': '', 'AE': ld['AE'], 'AF': ld['AF'], 'AG': '', 'AJ': ld['AJ'], 'AK': ld['AK'], 'AL': '',
                'AY': 'Loại 4',
                'AZ': _cmnd_gcn(o, owners_amend) if o else '',
                '_ma_ho_so': ma_ho_so, '_file_gcn': gcn_file, '_file_gt': gt_file, '_rel': rel,
                '_so_trang': f"{len(cert['trang']) if cert else 0} / {sum(1 for _ in gt_persons) and files.get('_gt_pages', 0)}",
                '_thoi_han': ld['_thoi_han'],
                '_muc_dich_raw': ld['ds'][0]['raw'] if ld['ds'] else '',
                '_nguon_goc_gcn': ld['AB_gcn'],
                '_sinh_nam_gcn': o.get('sinh_nam', '') if o else '',
                '_issues': [], '_fields_src': {},
            }
            ap_dung_nguon_goc(r)
            if opq['ly_do_q']:              # địa chỉ trên thẻ không đổi được sang 2 cấp: giữ nguyên văn, ô Q tô vàng
                r['_fields_src']['Q'] = {'conf': 0}
                r['_issues'].append(f'Cột Q giữ địa chỉ thường trú như thẻ GT, chưa đổi được sang 2 cấp: {opq["ly_do_q"]}')
            if o is not None:
                r['_fields_src']['H'] = o.get('src')
                if o.get('status') == 'mo':
                    r['_issues'].append('Cột H đọc mờ (độ tin cậy thấp), đối chiếu ảnh')
                if gt is not None and r['I'] == so_gt and so_gcn and so_gcn != so_gt:
                    r['_issues'].append(f'I theo CCCD trên thẻ GT ({so_gt}); GCN ghi {so_gcn}')
                elif gt is not None and so_gt and not la_cccd(so_gt):
                    r['_issues'].append(f'Thẻ GT ghi số {so_gt} (không phải CCCD 12 số): I lấy số trên GCN')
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
                if l_gt:
                    r['_issues'].append('GCN không ghi / không đọc được địa chỉ thường trú: L lấy theo thẻ GT, xem lại')
                elif not l_:
                    r['_issues'].append('GCN không ghi / không đọc được địa chỉ thường trú: để trống L')
                if pn and not r['N']:
                    r['_issues'].append(f'Không xác định được vai trò ({pn}, giới tính trống): điền N')
            elif gt is not None:
                r['_issues'].append(f'Không đọc được tên chủ trên GCN: H/I/J… để trống; thẻ GT ghi {_the_gt(gt)}')
            if gt is not None and o is not None:
                for iss in gt.get('issues', []):
                    r['_issues'].append(iss)
            if rel not in ('Chủ trên GCN',):
                r['_issues'].append(rel)
            if serial:
                r['_fields_src']['C'] = serial.get('src')
                if serial.get('status') == 'mo':
                    r['_issues'].append('Số phát hành đọc mờ')
            if ngay_cap:
                r['_fields_src']['D'] = ngay_cap.get('src')
            if sv:
                r['_fields_src']['E'] = sv.get('src')      # độ tin cậy thấp (đọc lại viết tay khác) → ô tô vàng
            if parcel:
                for kc, fld, v in (('T', parcel['so_to'], r['T']), ('U', parcel['so_thua'], r['U']), ('AA', parcel['dien_tich'], r['AA'])):
                    r['_fields_src'][kc] = fld.get('src')
                    if fld.get('raw') and fld.get('value') in ('', None):
                        r['_issues'].append(f'Cột {kc}: đọc "{fld["raw"]}" nhưng không chuẩn hóa được, để trống')
                    elif kc in ('T', 'U') and fld.get('value') not in ('', None) and not v:
                        r['_issues'].append(f'Cột {kc}: GCN ghi "{fld["value"]}" (không phải số tờ/thửa): để trống')
            if any(r[z] for z, _ in CAP_NGUON_GOC) and not r['D']:
                r['_issues'].append('Chưa có ngày cấp (D) để xác định sổ đỏ / sổ hồng: AB/AG/AL để trống, điền theo màu GCN')
            _ghi_loai_dat(r, ld)
            r['_issues'] += issues
            ap_dung_dia_chi_bddc(r)
            if r['_ly_do_vw']:
                r['_issues'].append(r['_ly_do_vw'])
            rows.append(r)
    _ap_dung_skill_viet_yen(rows, owners, gt_cua, cert, nhan, issues)
    return rows, issues


def _ap_dung_skill_viet_yen(rows, owners, gt_cua, cert, nhan, issues):
    """Quy tắc skill OCR Việt Yên (16/12/2026): (1) T (đất ở cũ) theo TDP — Dục Quang ODT, còn lại ONT (phân loại địa bàn 9:
    Dục Quang 612/613 ODT, TDP khác gần như toàn ONT); (2) chủ đã mất chưa đăng ký thừa kế → I = Chết, O/P/Q người nhận (đã ghép
    theo thẻ GT người khác), R = Thừa kế, nhãn THUA_KE_CAN_XAC_MINH + CẦN SOÁT; (3) đồng chủ (≥2 người) thiếu GT của một người →
    loại CẢ hồ sơ (_loai_ca_ho_so, classify/ly_do_xem_lai tính chưa đạt), trừ khi đã chuyển toàn bộ quyền cho một người (nhan 1 người)
    hoặc chủ đã mất theo (2). Mọi dòng gắn nhãn lỗi chuẩn."""
    import os
    don_vi = fold(os.environ.get(DON_VI_ENV) or '')
    bien_dong = ' '.join(fold(b.get('noi_dung', '')) for b in (cert or {}).get('bien_dong', []))
    chu_mat = bool(re.search(r'da\s*(chet|mat)\b|qua\s*doi', bien_dong)) and (not nhan or 'chua dang ky' in bien_dong or 'chua lam' in bien_dong)
    thieu_gt_dong_chu = len(owners) >= 2 and not chu_mat and any(id(o) not in gt_cua for o in owners)
    for r in rows:
        if str(r.get('_muc_dich_raw') or '').strip().upper() == 'T' and r.get('Z') == 'ONT' \
                and ('duc quang' in don_vi or 'duc quang' in fold(r.get('X') or '')):
            r['Z'] = 'ODT'
            r['_issues'].append('Cột Z = ODT: ký hiệu cũ "T" (đất ở) ở TDP Dục Quang ra ODT theo phân loại địa bàn (TDP khác ONT)')
        if chu_mat and r.get('H'):
            r['I'] = I_CHET
            if r.get('O'):
                r['R'] = 'Thừa kế'
            r.setdefault('_nhan_loi', []).append('THUA_KE_CAN_XAC_MINH')
            r['_issues'].append('CẦN SOÁT: chủ trên GCN đã mất, chưa thấy đăng ký thừa kế — I ghi Chết, O/P/Q người nhận, R Thừa kế; '
                                'xác minh quyền thừa kế trước khi đạt chuẩn')
        if thieu_gt_dong_chu:
            r['_loai_ca_ho_so'] = True
            r['_issues'].append('Đồng chủ thiếu giấy tờ của một người: loại cả hồ sơ sang Chưa đạt chuẩn (không giữ dòng người đủ giấy tờ)')
        gan_nhan_loi(r)
    if thieu_gt_dong_chu:
        issues.append('THIEU_GIAY_TO_DONG_CHU: đồng chủ thiếu GT — cả hồ sơ chưa đạt chuẩn')
    if chu_mat:
        issues.append('THUA_KE_CAN_XAC_MINH: chủ đã mất, cần xác minh thừa kế')


def bang_quy_doi_to():
    """Bảng quy đổi tờ GCN → tờ BĐĐC của địa bàn đang chọn (config.convert_sheet: dia_ban.json → config.SHEET_CONVERSION; người dùng chốt 02/11/2026: "tờ < 55 cộng 100" chỉ
    của Việt Yên, mỗi địa bàn một bảng). Địa bàn chưa có bảng → None (V/W để người kiểm điền)."""
    import config
    return config.convert_sheet()

DON_VI_ENV = 'GTDD_DON_VI'   # thôn / tổ của phiên đang xử lý (Bước 4 --don-vi, Bước 5 theo manifest 'don_vi') — xã cũ mặc định khi
                             # quy đổi tờ; để ở biến môi trường vì Bước 4 dựng dòng trong tiến trình con (ProcessPoolExecutor)


def dat_don_vi(ten):
    """Đặt thôn / tổ của phiên đang xử lý cho quy đổi tờ (bảng quy đổi "thon_xa_cu" — người dùng chốt 06/11/2026: hồ sơ An Đức đều
    thuộc xã Đan Hội cũ). ten rỗng / None → bỏ. → giá trị trước đó (để đặt lại)."""
    import os
    cu = os.environ.get(DON_VI_ENV)
    if ten and str(ten).strip():
        os.environ[DON_VI_ENV] = str(ten).strip()
    else:
        os.environ.pop(DON_VI_ENV, None)
    return cu


@loi_rust.choose('khoa_dia_danh')
def _k(s):
    """Chuỗi so tên địa danh: NFC → bỏ dấu, chữ thường (fold), mọi ký tự khác chữ / số thành một khoảng trắng."""
    return re.sub(r'[^a-z0-9]+', ' ', fold(unicodedata.normalize('NFC', str(s or '')))).strip()


def _xa_cu(dia_chi_goc, bang):
    """Mục xã cũ của bảng có tên trong địa chỉ thửa máy đọc trên GCN (so sau fold, theo cả từ; ưu tiên tên đứng sau "xã" — thôn mới
    trùng tên xã cũ như "Thôn Vũ Xá, xã Cẩm Lý"). Không thấy, hoặc thấy hai xã khác nhau → None. Một xã cũ có nhiều khoảng (ví dụ
    Minh Đức) thì trả mục đầu tiên của tên đó — tờ đang xét thuộc khoảng nào do to_thua_bddc chọn sau (_muc_cua_ten)."""
    a = f' {_k(dia_chi_goc)} '
    ds = bang.get('xa_cu') or []
    for mau in (' xa {} ', ' {} '):
        thay = [x for x in ds if mau.format(_k(x['ten'])) in a]
        if thay:
            return thay[0] if len({_k(x['ten']) for x in thay}) == 1 else None
    return None


def _muc_cua_ten(bang, ten, so):
    """Trong các mục cùng tên xã cũ, lấy mục có khoảng chứa tờ `so`; không mục nào chứa → mục đầu tiên của tên đó (tờ ngoài mọi
    khoảng giữ nguyên số). Tên không có trong bảng → None."""
    ds = [m for m in bang.get('xa_cu') or [] if _k(m['ten']) == _k(ten)]
    return next((m for m in ds if int(m['to_tu']) <= so <= int(m['to_den'])), ds[0] if ds else None)


@loi_rust.choose('xa_ngoai')
def _xa_ngoai(dia_chi_goc, bang):
    """Phần "xã / thị trấn / phường <tên>" của địa chỉ thửa mà tên không phải xã cũ nào của bảng, cũng không phải xã mới (bang
    "xa_moi") — thửa ở địa phương khác (BB 100023: "Thôn Giếng, xã Khám Lạng"). Tên gần giống một xã của bảng (OCR đọc nhầm một chữ:
    "xã Đại Hội" ↔ Đan Hội) vẫn tính là của địa bàn. Tách theo dấu phẩy / gạch. → phần đó, hoặc ''."""
    from difflib import SequenceMatcher
    biet = {_k(m['ten']) for m in bang.get('xa_cu') or []} | {_k(bang.get('xa_moi'))}
    biet.discard('')
    for phan in re.split(r'[,;\-–]', str(dia_chi_goc or '')):
        m = re.match(r'(?:xa|thi tran|phuong) (.+)$', _k(phan))
        if m and not any(SequenceMatcher(None, m.group(1), b).ratio() >= 0.8 for b in biet):
            return phan.strip()
    return ''


def chon_xa_cu(dia_chi_goc, bang=None):
    """Mục xã cũ để quy đổi tờ → (mục hoặc None, lý do khi thửa ở xã ngoài địa bàn). Theo tên xã cũ trong địa chỉ thửa trên GCN; phiên
    của thôn có trong "thon_xa_cu" (An Đức → Đan Hội, 06/11/2026): địa chỉ không ghi xã cũ, hoặc chỉ ghi xã mới ("xã Cẩm Lý" — tên xã
    mới trùng tên một xã cũ) → xã cũ của thôn; địa chỉ ghi xã ngoài địa bàn → (None, lý do)."""
    bang = bang_quy_doi_to() if bang is None else bang
    if not bang or not bang.get('xa_cu'):
        return None, ''
    import os
    xa = _xa_cu(dia_chi_goc, bang)
    don_vi = os.environ.get(DON_VI_ENV)
    ten = next((x for t, x in (bang.get('thon_xa_cu') or {}).items() if _k(t) == _k(don_vi)), None) if don_vi else None
    mac_dinh = next((m for m in bang['xa_cu'] if _k(m['ten']) == _k(ten)), None) if ten else None
    if mac_dinh is None:
        return xa, ''
    if ngoai := _xa_ngoai(dia_chi_goc, bang):
        return None, f'Địa chỉ thửa trên GCN ở {ngoai}, ngoài các xã cũ của địa bàn'
    if xa is None or _k(xa['ten']) == _k(bang.get('xa_moi')):
        return mac_dinh, ''
    return xa, ''

def to_thua_bddc(t, u, dia_chi_goc='', bang=None):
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
    bang = bang_quy_doi_to() if bang is None else bang
    if not t.isdigit():
        return '', u, ''
    if not bang:
        return '', u, 'Địa bàn chưa có bảng quy đổi tờ: điền tay V theo bản đồ địa chính'
    so = int(t)

    def theo_muc(m):
        tu, den, cong = int(m['to_tu']), int(m['to_den']), int(m.get('cong') or 0)
        return str(so + cong) if tu <= so <= den else str(so)
    if bang.get('xa_cu'):
        xa, ngoai = chon_xa_cu(dia_chi_goc, bang)
        if ngoai:
            return '', u, f'{ngoai}: không quy đổi tờ {t} — điền tay V nếu thửa thuộc địa bàn'
        if xa is not None:
            return theo_muc(_muc_cua_ten(bang, xa['ten'], so) or xa), u, ''
        cac = {theo_muc(_muc_cua_ten(bang, ten, so)) for ten in {_k(m['ten']) for m in bang['xa_cu']}}
        if len(cac) == 1:
            return cac.pop(), u, ''
        return '', u, (f'Không rõ xã cũ trong địa chỉ thửa trên GCN để quy đổi tờ {t} (có thể là {", ".join(sorted(cac, key=int))}): '
                       'điền tay V theo bản đồ địa chính')
    for m in bang.get('mac_dinh') or []:
        tu, den, cong = int(m['to_tu']), int(m['to_den']), int(m.get('cong') or 0)
        if tu <= so <= den:
            return str(so + cong), u, ''
        if tu + cong <= so <= den + cong:
            return str(so), u, ''
    return '', u, f'Tờ {t} trên GCN ngoài bảng quy đổi tờ: điền tay V theo bản đồ địa chính'


def ap_dung_dia_chi_bddc(row):
    """X giữ địa chỉ thửa như GCN (cachnhap 05/11/2026 — không đổi sang 2 cấp; chỉ bỏ nhãn "Địa chỉ:" và dấu câu cuối), B = mã ĐVHC cấp
    xã (ocr/dia_chi.ma_xa); V/W từ T/U khi còn trống (to_thua_bddc — xã cũ lấy từ địa chỉ thửa máy đọc '_dia_chi_goc'; lý do V không
    tính được ở '_ly_do_vw'). Gọi ở Bước 4 (dòng máy đọc) và gọi lại ở Bước 5 sau khi ghép giá trị người kiểm (X/T/U có thể đã sửa).
    Dòng đơn ĐKĐĐ (ocr/don_dkdd.la_dong_ddk, 05/11/2026): tờ/thửa trên đơn đã là bản đồ địa chính nên KHÔNG quy đổi — V/W trống thì
    chép đúng T/U (21/11/2026, người dùng: "nếu là đơn dkdd chúng ta sẽ ghi tờ thửa vào V · Số tờ BĐĐC và W · Số thửa BĐĐC"; trước đó
    máy để trống V/W); C tính lại từ mã xã + V + W, V/W thiếu thì T + U (don_dkdd.c_dong — người kiểm sửa → C đổi theo; thiếu cả hai
    cặp → C trống)."""
    from ocr import don_dkdd
    row.setdefault('_dia_chi_goc', row.get('X') or '')
    row['X'] = dia_chi.goc(row.get('X'))
    row['B'] = dia_chi.ma_xa(row['X'] or row['_dia_chi_goc'])
    row['_ly_do_vw'] = ''
    if don_dkdd.la_dong_ddk(row):
        if row.get('V') in ('', None) and row.get('W') in ('', None):
            row['V'], row['W'] = so_to_thua(row.get('T')), so_to_thua(row.get('U'))
        row['C'] = don_dkdd.c_dong(row['B'], row.get('V'), row.get('W'), row.get('T'), row.get('U'))
        return row
    if row.get('V') in ('', None) and row.get('W') in ('', None):
        row['V'], row['W'], row['_ly_do_vw'] = to_thua_bddc(row.get('T'), row.get('U'), row['_dia_chi_goc'])
    return row


def _j_chi_nam(row):
    """J có giá trị nhưng chưa phải ngày đủ: chỉ có năm sinh (GCN không ghi ngày tháng — chốt 03/11/2026) hoặc chữ người kiểm gõ tự do
    (10/11/2026)."""
    return row.get('J') not in ('', None) and not isinstance(row['J'], date)


def cot_bat_buoc(row):
    """Cột bắt buộc để dòng "Đủ": GCN → C, D, I, J; dòng đơn ĐKĐĐ (không có ngày cấp) → C, I, J, T, U (05/11/2026)."""
    from ocr import don_dkdd
    return ('C', 'I', 'J', 'T', 'U') if don_dkdd.la_dong_ddk(row) else ('C', 'D', 'I', 'J')


def ly_do_xem_lai(row):
    """Lý do dòng báo cáo cần bổ sung (tô vàng trong BIEU 01; rỗng = hoàn chỉnh): thiếu C/D/I/J (dòng đơn: C/I/J/T/U); J chỉ có năm
    hoặc chữ chưa phải ngày đủ; thiếu địa chỉ thửa (X); bộ loại đất/diện tích (Z/AA, AE/AF, AJ/AK) chỉ có một bên."""
    out = [f'Thiếu {k}' for k in cot_bat_buoc(row) if row.get(k) in ('', None)]
    if row.get('_loai_ca_ho_so'):
        out.append('Đồng chủ thiếu giấy tờ: loại cả hồ sơ (THIEU_GIAY_TO_DONG_CHU)')
    if _j_chi_nam(row):
        out.append(f'J chỉ có năm sinh {row["J"]} (GCN không ghi ngày tháng)' if re.fullmatch(r'(18|19|20)\d\d', str(row['J']).strip())
                   else f'J chưa phải ngày đủ dd/mm/yyyy: "{row["J"]}"')
    if row.get('X') in ('', None):
        out.append('Thiếu địa chỉ thửa đất (X)')
    for a, b in CAP_LOAI_DAT:
        if (row.get(a) in ('', None)) != (row.get(b) in ('', None)):
            out.append(f'Chỉ có một trong hai cột {a}/{b} (loại đất / diện tích)')
    return out


def classify(row):
    """'Đủ C, D, I, J' hoặc 'Thiếu ...' — chỉ xét các cột bắt buộc (cot_bat_buoc; dòng đơn ĐKĐĐ: 'Đủ C, I, J, T, U'), giá trị rỗng (J chỉ
    có năm sinh) coi là thiếu. Mọi chuỗi "Đủ" đều bắt đầu bằng 'Đủ' (bộ lọc trang Rà soát, tong_ket)."""
    if row.get('_loai_ca_ho_so'):
        return 'Thiếu GT đồng chủ (loại cả hồ sơ)'
    cot = cot_bat_buoc(row)
    missing = [k for k in cot if row.get(k) in ('', None) or (k == 'J' and _j_chi_nam(row))]
    return 'Đủ ' + ', '.join(cot) if not missing else 'Thiếu ' + ', '.join(missing)
