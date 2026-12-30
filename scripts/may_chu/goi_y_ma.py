"""Đọc mã hồ sơ (số phát hành GCN, ví dụ "AA 00305474", "CV 300012") từ ảnh trang GCN đầu bằng RapidOCR (ocr/toa_do.py — offline,
không gửi ảnh ra ngoài). Người dùng chốt 09/11/2026: máy tự đặt mã, người chụp không phải xác nhận, sai thì sửa trên trang Tiếp nhận;
can_kiem=True khi không chắc (trang Tiếp nhận xếp lên đầu, chặn chuyển).

Đợt A (tối 09/11/2026, theo chính sách của Bá Nin Quét — 192 GCN thật: 52 % tự đặt, 0 sai): OCR nhiều BIẾN THỂ của ảnh bìa (toàn
trang, nửa dưới, góc dưới phải, kênh đỏ, chân trái bìa dọc; xoay ±90° chỉ khi các biến thể đứng không ra gì), mỗi biến thể góp tối đa
MỘT phiếu cho một mã. Mã chỉ được coi là CHẮC (can_kiem=False) khi đủ: đúng một mã khác nhau trong mọi biến thể, ≥ 2 phiếu, điểm tốt nhất
≥ CONFIDENT_SCORE, ít nhất một lần đọc sạch (không phải nhờ sửa chữ → số như O→0), không biến thể nào lỗi. Trang GCN đầu là trang nội dung
(≥ CONTENT_KEYWORD_MIN từ khóa thửa đất / tờ bản đồ / diện tích… sau khi bỏ dấu — người chụp chụp mặt trong trước) → không có mã, cần
kiểm, lý do 'trang_noi_dung'. Luôn chạy đủ biến thể đứng, không dừng sớm: ứng viên thứ hai chính là tín hiệu chặn tự đặt."""

import re
from collections import Counter

import config
from ocr import toa_do

# 1–2 chữ cái + 6 hoặc 8 chữ số, có thể cách một khoảng trắng; không dính vào chữ/số khác ("CCCD 012345678901" không khớp). GCN cũ
# (trước 2009) tiền tố một chữ ("Q 616685", "U 947134") — nhận nhưng không bao giờ chắc (Bá Nin Quét: mọi ca đọc sai đều ở nhóm này).
CODE_GCN_CHEAP = re.compile(r'(?<![A-Z0-9])([A-Z]{1,2})\s?(\d{6}|\d{8})(?![0-9])')
_NUMBER_LABEL_RE = re.compile(r'(?<![A-Z0-9])S[OÔỐỔỒỖỘ0]\s*:?\s*(?=[A-Z]{1,2}\s?\d{6})')     # nhãn "Số" dính vào mã: "SOU 947134" → "U 947134"
_LETTER_FIX = str.maketrans({'0': 'O', '1': 'I', '8': 'B', '5': 'S', '2': 'Z', '6': 'G'})   # số nhận nhầm chữ trong tiền tố ("B0 540157")
CONFIDENT_SCORE = 0.9                     # điểm RapidOCR tốt nhất của mã phải ≥ mức này mới chắc (Vision của Bá Nin Quét dùng 0,99; RapidOCR hiếm khi tới)
CONFIDENT_VOTES = 2                      # mã chắc cần ≥ 2 biến thể cùng đọc ra
CONTENT_KEYWORD_MIN = 3             # ≥ 3 từ khóa mục "Thửa đất" → trang nội dung, không phải bìa (Bá Nin Quét dùng 2; bìa cũ có "số vào sổ")
CONTENT_KEYWORDS = ('thua dat so', 'to ban do so', 'dien tich', 'hinh thuc su dung', 'muc dich su dung', 'thoi han su dung',
                    'nguon goc su dung')
_DIGIT_FIX = str.maketrans({'O': '0', 'Ô': '0', 'Q': '0', 'D': '0', 'I': '1', 'L': '1', 'B': '8', 'S': '5', 'Z': '2'})
REASON_NAME = {'': '', 'trang_noi_dung': 'Trang GCN đầu là trang nội dung — chụp lại bìa trước',
             'khong_doc_duoc': 'Không đọc được mã trên ảnh bìa', 'nhieu_ung_vien': 'Đọc ra nhiều mã khác nhau',
             'mot_phieu': 'Chỉ một lần đọc ra mã', 'diem_thap': 'Chữ mờ, máy đọc không chắc',
             'sua_chu_so': 'Mã có chữ bị đoán thành số (O→0…)', 'tien_to_1_chu': 'Mã chỉ có một chữ cái đầu — kiểm lại',
             'bien_the_loi': 'Một phần ảnh không đọc được',
             'trung_ngay': 'Trùng mã với hồ sơ khác trong ngày', 'khong_rapidocr': 'Máy chủ không có RapidOCR',
             'bia_doi': 'Trang bìa GCN vừa được thay — mã đọc từ bìa cũ'}


def _candidates_in_line(text):
    """Các mã trong một dòng chữ OCR → [(mã, sửa)] — sửa=True khi phần số có chữ phải đoán thành số (O→0, I→1, B→8…)."""
    upper = _NUMBER_LABEL_RE.sub('', text.upper())
    found = {}
    for m in CODE_GCN_CHEAP.finditer(upper):                                   # đọc sạch trước
        if set(m[2]) != {'0'}:
            found[f'{m[1]} {m[2]}'] = False
    for m in re.finditer(r'(?<![A-Z0-9])([A-Z0-9]{1,2})\s?([A-Z0-9]{6}|[A-Z0-9]{8})(?![A-Z0-9])', upper):
        letters, digits = m[1].translate(_LETTER_FIX), m[2].translate(_DIGIT_FIX)
        if sum(c.isdigit() for c in m[1]) > 1 or len(m[1]) == 1 and m[1].isdigit():    # tiền tố đoán tối đa một ký tự, không đoán cả
            continue
        code = f'{letters} {digits}'
        if letters.isalpha() and digits.isdigit() and set(digits) != {'0'} and code not in found:
            found[code] = True
    return list(found.items())


def _slip_of_variable_card(lines):
    """Dòng khung_dong của một biến thể → {mã: (điểm tốt nhất, sửa)} — mỗi biến thể một phiếu cho mỗi mã."""
    votes = {}
    for text, x0, y0, x1, y1, conf in lines:
        if re.fullmatch(r'\D*\d{12}\D*', text.strip()):              # số CCCD 12 chữ số: không phải mã GCN
            continue
        if 'vao so' in config.unaccented(text):                          # "Số vào sổ cấp GCN: CH 012345" trên bìa cũ không phải số phát hành
            continue
        for code, fixed in _candidates_in_line(text):
            score = float(conf)
            previous = votes.get(code)
            if previous is None or score > previous[0] or (score == previous[0] and not fixed):
                votes[code] = (score, fixed if previous is None else (previous[1] and fixed))
    return votes


def _is_content_page(all_lines):
    text = config.unaccented(' '.join(str(t[0]) for row in all_lines for t in row))
    text = ' '.join(text.split())
    return sum(1 for keyword in CONTENT_KEYWORDS if keyword in text) >= CONTENT_KEYWORD_MIN


# Vùng (x0, y0, x1, y1 — 0–1 theo ảnh gốc) của từng biến thể đứng: _variants cắt theo đây, _frame_of_code đổi khung dòng về ảnh gốc
_REGIONS = {'toan': (0, 0, 1, 1), 'duoi': (0, 0.55, 1, 1), 'goc_phai': (0.5, 0.55, 1, 1), 'do': (0, 0, 1, 1), 'chan_trai': (0, 0.6, 0.55, 1)}


def _variants(img):
    """[(tên, ảnh PIL)] các biến thể đứng của ảnh bìa (toàn trang, nửa dưới, góc dưới phải, kênh đỏ, chân trái)."""
    w, h = img.size
    red = img.getchannel('R').convert('RGB')                            # chữ tối trên bìa đỏ / hồng: kênh đỏ tương phản hơn
    crop = lambda name: img.crop(tuple(int(c * v) for c, v in zip((w, h, w, h), _REGIONS[name])))
    return [('toan', img), ('duoi', crop('duoi')), ('goc_phai', crop('goc_phai')), ('do', red), ('chan_trai', crop('chan_trai'))]


def _frame_of_code(code, lines_by_name):
    """Khung [x0, y0, x1, y1] (0–1 theo ảnh gốc) của dòng điểm cao nhất đọc ra `ma` trong các biến thể đứng ({tên: dòng khung_dong});
    chỉ ra mã ở biến thể xoay → None. Trang Đổi tên theo mã GCN cắt ảnh quanh khung này cho người so bằng mắt."""
    best = None
    for name, (vx0, vy0, vx1, vy1) in _REGIONS.items():
        for text, x0, y0, x1, y1, conf in lines_by_name.get(name, ()):
            if (best is None or conf > best[0]) and any(m == code for m, _ in _candidates_in_line(text)):
                rx, ry = vx1 - vx0, vy1 - vy0
                best = (conf, [round(vx0 + x0 * rx, 4), round(vy0 + y0 * ry, 4), round(vx0 + x1 * rx, 4), round(vy0 + y1 * ry, 4)])
    return best and best[1]


def _rotated_variants(img):
    return [('xoay_trai', img.transpose(2)), ('xoay_phai', img.transpose(4))]         # ROTATE_90, ROTATE_270


def _decision_fixed(votes, failed, all_lines):
    """phieu: {tên biến thể: {mã: (điểm, sửa)}} → dict kết quả."""
    if all_lines and _is_content_page(all_lines):
        return {'ma': None, 'can_kiem': True, 'ung_vien': [], 'ly_do': 'trang_noi_dung', 'phieu': {}}
    counts, scores, clean = Counter(), {}, {}
    for variant, entries in votes.items():
        for code, (score, fixed) in entries.items():
            counts[code] += 1
            scores[code] = max(scores.get(code, 0.0), score)
            clean[code] = clean.get(code, False) or not fixed
    if not counts:
        return {'ma': None, 'can_kiem': True, 'ung_vien': [], 'ly_do': 'bien_the_loi' if failed else 'khong_doc_duoc', 'phieu': {}}
    ranked = sorted(counts, key=lambda c: (counts[c], scores[c]), reverse=True)
    code = ranked[0]
    if len(ranked) > 1:
        reason = 'nhieu_ung_vien'
    elif counts[code] < CONFIDENT_VOTES:
        reason = 'mot_phieu'
    elif scores[code] < CONFIDENT_SCORE:
        reason = 'diem_thap'
    elif not clean[code]:
        reason = 'sua_chu_so'
    elif len(code.split()[0]) < 2:
        reason = 'tien_to_1_chu'
    elif failed:
        reason = 'bien_the_loi'
    else:
        reason = ''
    return {'ma': code, 'can_kiem': bool(reason), 'ung_vien': ranked[:3], 'ly_do': reason,
            'phieu': {c: {'phieu': counts[c], 'diem': round(scores[c], 3), 'sach': clean[c]} for c in ranked[:3]}}


def _read_code_one_pass(image_2, flow=2, *, row=None):
    """Một lượt đọc mã trên một ảnh (các biến thể đứng, rồi xoay) — read_code gọi một lần, hoặc hai lần khi tiền xử lý (CN-10)."""
    if row is not None:
        entries = row if isinstance(row, dict) else {'toan': row}
        return _decision_fixed({variant: _slip_of_variable_card(lines) for variant, lines in entries.items()}, False, list(entries.values()))
    if not toa_do.has_rapidocr():
        return {'ma': None, 'can_kiem': True, 'ung_vien': [], 'ly_do': 'khong_rapidocr', 'phieu': {}}
    try:
        img = toa_do._image(image_2)
    except Exception:
        return {'ma': None, 'can_kiem': True, 'ung_vien': [], 'ly_do': 'bien_the_loi', 'phieu': {}}
    votes, lines_by_name, failed = {}, {}, False
    for group in (_variants(img), _rotated_variants(img)):
        for name, image in group:
            try:
                lines = toa_do.row_frames(image, flow)
            except Exception:                      # model lỗi / ảnh lạ: không chặn tải lên, chỉ không chắc
                failed = True
                continue
            lines_by_name[name] = lines
            votes[name] = _slip_of_variable_card(lines)
        if any(votes.values()):                    # biến thể đứng đã ra mã → không cần xoay
            break
    result = _decision_fixed(votes, failed, list(lines_by_name.values()))
    result['khung'] = _frame_of_code(result['ma'], lines_by_name) if result['ma'] else None
    return result


# Tiền xử lý có điều kiện (CN-10, 28/11/2026 — ocr/tien_xu_ly.py, số đo docs/cac-buoc.md mục Tiền xử lý ảnh điện thoại trước RapidOCR):
# chỉ khi lượt thường CHƯA CHẮC (lý do dưới đây) mới đọc thêm một lượt trên ảnh đã tiền xử lý; lấy lượt đó khi nó chắc, hoặc khi lượt
# thường không ra mã nào. config.CODE_IMAGE_PREPROCESS: '' = tắt (mặc định); 'theo_chi_so' = chỉ khi ảnh xấu theo chỉ số rẻ, áp phép ứng với
# lý do xấu; tên một phép của tien_xu_ly.OPERATIONS (vd 'khu_nhieu' — tốt nhất trên bộ chuẩn) = áp phép đó mỗi lần lượt thường chưa chắc.
PREPROCESS_RETRY_REASONS = {'khong_doc_duoc', 'mot_phieu', 'diem_thap', 'sua_chu_so', 'nhieu_ung_vien', 'bien_the_loi'}


def _reread_preprocessed(image, result, flow, mode):
    from ocr import tien_xu_ly
    try:
        img = toa_do._image(image)
        if mode == 'theo_chi_so':
            metrics = tien_xu_ly.image_metrics(img)
            reasons = tien_xu_ly.quality_reasons(metrics)
            if not reasons:
                return result
            fixed = tien_xu_ly.preprocess_image(img, reasons, metrics)
        elif mode in tien_xu_ly.OPERATIONS:
            reasons = [mode]
            fixed = tien_xu_ly.apply_operation(img, mode)
        else:                                      # giá trị lạ trong config: như tắt
            return result
    except Exception:                              # ảnh lạ: giữ lượt thường
        return result
    retry = _read_code_one_pass(fixed, flow)
    if retry['can_kiem'] and (result['ma'] or not retry['ma']):
        return result
    if fixed.size != img.size or 'nghieng' in reasons:    # ảnh đã xoay / phóng: khung theo ảnh mới — trang Đổi tên lấy cả trang
        retry['khung'] = None
    retry['tien_xu_ly'] = reasons
    return retry


def read_code(image, flow=2, *, row=None):
    """→ {'ma', 'can_kiem', 'ung_vien', 'ly_do', 'phieu'} (+ 'khung': vị trí mã trên ảnh, xem _frame_of_code — chỉ khi đọc ảnh thật;
    + 'tien_xu_ly': [lý do ảnh xấu | tên phép] khi kết quả lấy từ lượt đọc trên ảnh đã tiền xử lý). anh: bytes JPEG / ảnh PIL trang
    GCN đầu. dong (test): kết quả khung_dong sẵn — một danh sách dòng (coi là một biến thể) hoặc {tên biến thể: dòng}."""
    result = _read_code_one_pass(image, flow, row=row)
    mode = getattr(config, 'CODE_IMAGE_PREPROCESS', '')
    if row is None and mode and result['can_kiem'] and result['ly_do'] in PREPROCESS_RETRY_REASONS:
        return _reread_preprocessed(image, result, flow, mode)
    return result


# Khoanh vùng đọc mã (14/11/2026, học "Chọn vùng OCR" của CamScan): người kiểm khoanh quanh số phát hành trên ảnh bìa ở trang Tiếp nhận
# khi máy đọc sai / không ra. Vùng khoanh thường sát chữ: đọc trong cửa sổ cỡ góc bìa (tối thiểu VUNG_TOI_THIEU của ảnh, giữa là vùng
# khoanh) để RapidOCR thấy và cắt dòng như lượt tự động, nhưng chỉ nhận dòng có tâm nằm trong vùng khoanh.
MIN_REGION = (0.45, 0.26)


def of_number_region(region):
    """vung [x0, y0, x1, y1] (0–1 theo ảnh) → (cửa sổ đọc [x0, y0, x1, y1] 0–1 theo ảnh, vùng khoanh 0–1 theo cửa sổ)."""
    x0, x1 = sorted(min(max(float(v), 0.0), 1.0) for v in (region[0], region[2]))
    y0, y1 = sorted(min(max(float(v), 0.0), 1.0) for v in (region[1], region[3]))
    width, height = max(x1 - x0, MIN_REGION[0]), max(y1 - y0, MIN_REGION[1])
    cx0 = min(max((x0 + x1 - width) / 2, 0.0), 1.0 - width)
    cy0 = min(max((y0 + y1 - height) / 2, 0.0), 1.0 - height)
    return [cx0, cy0, cx0 + width, cy0 + height], [(x0 - cx0) / width, (y0 - cy0) / height, (x1 - cx0) / width, (y1 - cy0) / height]


def _inside_region(lines, region):
    x0, y0, x1, y1 = region
    return [line for line in lines if x0 <= (line[1] + line[3]) / 2 <= x1 and y0 <= (line[2] + line[4]) / 2 <= y1]


def read_code_region(image_2, region, flow=2, *, row=None):
    """Đọc mã chỉ trong vùng người khoanh → {'ma': mã nhiều phiếu / điểm cao nhất | None, 'ung_vien': [≤ 3 mã]}. Hai biến thể của cửa
    sổ (ảnh thường, kênh đỏ). Kết quả là gợi ý để người kiểm bấm Xác nhận — không tự đặt chắc. anh: bytes JPEG / ảnh PIL đã như trang
    hiện ra (nắn + xoay); dong (test): {tên biến thể: dòng khung_dong theo cửa sổ} hoặc một danh sách dòng."""
    window, marked = of_number_region(region)
    if row is not None:
        entries = row if isinstance(row, dict) else {'toan': row}
    else:
        if not toa_do.has_rapidocr():
            raise RuntimeError('Máy này chưa cài RapidOCR — không đọc mã trong vùng được; gõ mã theo ảnh bìa')
        img = toa_do._image(image_2)
        w, h = img.size
        cropped = img.crop(tuple(int(round(c * v)) for c, v in zip((w, h, w, h), window)))
        entries = {}
        for name, image in (('toan', cropped), ('do', cropped.getchannel('R').convert('RGB'))):
            try:
                entries[name] = toa_do.row_frames(image, flow)
            except Exception:                      # model lỗi ở một biến thể: đọc tiếp biến thể kia
                continue
    counts, scores = Counter(), {}
    for lines in entries.values():
        for code, (score, _) in _slip_of_variable_card(_inside_region(lines, marked)).items():
            counts[code] += 1
            scores[code] = max(scores.get(code, 0.0), score)
    ranked = sorted(counts, key=lambda c: (counts[c], scores[c]), reverse=True)
    return {'ma': ranked[0] if ranked else None, 'ung_vien': ranked[:3]}


def code_suggestion(image, flow=2, *, row=None):
    """→ (mã | None, can_kiem, [ứng viên theo phiếu / điểm giảm]) — dạng gọn của read_code."""
    result = read_code(image, flow, row=row)
    return result['ma'], result['can_kiem'], result['ung_vien']


try:                                              # BANIN_MA_RUST=1 / so: đọc mã bìa cả đường bằng Rust (scripts/ocr_rust.py); tắt (mặc định) thì nguyên hàm
    import ocr_rust as _OCR_RUST
    _read_code_one_pass = _OCR_RUST.choose_read_code(_read_code_one_pass, namespace=vars(toa_do))   # cả lượt tiền xử lý (ảnh đã sửa) đi cùng đường
    read_code_region = _OCR_RUST.choose_read_code_region(read_code_region, namespace=vars(toa_do))
except ImportError:
    pass
