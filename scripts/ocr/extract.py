"""
Đọc PDF và trích trường từ GT (CCCD/CMND) và GCN.

Luồng một trang: render ảnh (pypdfium2, ~300 dpi) → lấy text layer nếu PDF có chữ, nếu không thì OCR:
  - engine 'llm'  : Gemini/OpenAI qua ocr.llm_ocr chép nguyên văn (mặc định từ 22/10/2026, ảnh rời máy);
  - engine 'tesseract' hoặc khi LLM lỗi: Tesseract cục bộ, GCN đọc hai lượt ('vie' chữ có dấu + 'vie+eng'
    bù trường số ở pr.alt), CCCD đọc 'vie+eng' rồi đọc lại dòng tên bằng 'vie'.
Sau đó parse_gt_page / parse_gcn_pages dùng regex trên text đã bỏ dấu (fold giữ nguyên độ dài để truy ngược).

Mọi trường trả về dạng {'raw': nguyên văn, 'value': giá trị chuẩn hóa, 'src': {file, page, bbox, conf}, 'status'}
để người rà soát truy ngược được; bbox chỉ có khi OCR bằng Tesseract (LLM không trả tọa độ).
Không đọc chắc thì value để trống, raw giữ phần đọc được; không suy diễn dấu, quan hệ hay ngày tháng.
"""

import os
import re
import time
import unicodedata
from dataclasses import dataclass, field
from functools import partial
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pypdfium2 as pdfium
from PIL import Image, ImageOps
from pypdf import PdfReader

import config
import loi_rust

RENDER_SCALE = 300 / 72          # ~300 dpi
MAX_RENDER_SIDE = 3600           # px: PDF CamScanner có trang khổ rất lớn (130 Mpx ở 300 dpi) → chặn cạnh dài, A4 vẫn ≥ 300 dpi
MIN_CONF_OK = 70                 # Dưới ngưỡng: đánh dấu "mờ" để người kiểm
GOOD_WORDS_ENOUGH = 40           # Số "từ thật" đủ để không thử xoay/phóng to thêm


# ----------------------------------------------------------------------------
# Cấu trúc dữ liệu
# ----------------------------------------------------------------------------
@dataclass
class Word:
    text: str
    conf: float
    x: int
    y: int
    w: int
    h: int
    line: int


@dataclass
class PageRead:
    file: str
    page: int                     # 1-based
    image: str = ''
    width: int = 0
    height: int = 0
    rotation: int = 0             # Góc đã xoay để OCR
    engine: str = ''              # text-layer / tesseract / none
    status: str = ''              # ok / loi / thieu_engine / chan (loại ảnh không được gửi model — config.LLM_SEND_ALLOWED)
    error: str = ''
    text: str = ''
    words: list = field(default_factory=list)
    offsets: list = field(default_factory=list)   # (start, end, word_idx) trong text
    mean_conf: float = 0.0
    alt: object = None            # PageRead đọc bằng ngôn ngữ phụ (vie+eng) cùng góc xoay, dùng bù trường số
    text_focus: str = ''          # LLM: lượt đọc lại chỉ dòng ngày ký + số vào sổ (chữ viết tay), xem _apply_focus


# ----------------------------------------------------------------------------
# Render + OCR
# ----------------------------------------------------------------------------
def tesseract_available():
    exe = config.find_tesseract()
    return bool(exe and (config.TESSDATA_DIR / 'vie.traineddata').exists())


def _pytesseract():
    import pytesseract
    exe = config.find_tesseract()
    if exe:
        pytesseract.pytesseract.tesseract_cmd = str(exe)
    return pytesseract


def _tessdata_path():
    """Tesseract trên Windows không nhận đường dẫn có dấu tiếng Việt: dùng tên ngắn 8.3 nếu có."""
    p = str(config.TESSDATA_DIR)
    try:
        if p.isascii():
            return p
        import ctypes
        buf = ctypes.create_unicode_buffer(512)
        if ctypes.windll.kernel32.GetShortPathNameW(p, buf, 512):
            return buf.value
    except Exception:  # noqa: BLE001
        pass
    return p


def _tessdata_arg():
    """Đặt TESSDATA_PREFIX (pytesseract trên Windows giữ nguyên dấu nháy trong config, nên không dùng --tessdata-dir có nháy)."""
    p = _tessdata_path()
    os.environ['TESSDATA_PREFIX'] = p
    return '' if ' ' in p else f'--tessdata-dir {p}'


def render_pdf(pdf_path, out_dir, scale=RENDER_SCALE, save=True):
    """Render mọi trang thành PNG; trả danh sách (trang, đường dẫn ảnh, w, h). Không sửa PDF nguồn. luu=False: chỉ cần kích cỡ trang
    (Bước 4 đơn ĐKĐĐ _page_new, 11/11/2026) — không mã hóa / ghi PNG (chậm nhất ở trang độ phân giải cao), đường dẫn trả về không có
    file."""
    out_dir = Path(out_dir)
    if save:
        out_dir.mkdir(parents=True, exist_ok=True)
    pages = []
    stem = Path(pdf_path).stem
    with config.PDFIUM_LOCK:                      # pypdfium2 không an toàn đa luồng (11/11/2026): luồng khung / trang Rà soát cùng tiến trình
        read = pdfium.PdfDocument(str(pdf_path))
        try:
            for i in range(len(read)):
                page = read[i]
                w_pt, h_pt = page.get_size()
                sc = min(scale, MAX_RENDER_SIDE / max(w_pt, h_pt, 1.0))
                bm = page.render(scale=sc)
                p = out_dir / f'{stem}_p{i + 1}.png'
                if save:
                    bm.to_pil().save(p)
                pages.append((i + 1, str(p), bm.width, bm.height))
        finally:
            read.close()                           # không giữ tay nắm PDF nguồn tới khi GC
    return pages


def text_layer(pdf_path):
    """Text layer từng trang (NFC: chữ PDF có thể lưu dấu rời, regex trên fold() không bắt được)."""
    try:
        reader = PdfReader(str(pdf_path))
        return [unicodedata.normalize('NFC', p.extract_text() or '').strip() for p in reader.pages]
    except Exception:  # noqa: BLE001
        return []


def _fill_words(pr, data):
    """Đổ kết quả image_to_data vào PageRead: từ + tọa độ + độ tin cậy, text ghép theo dòng, offset để truy ngược. Từ về NFC TRƯỚC khi
    tính offset (fold() giữ nguyên độ dài nên không chuẩn hóa ở đó được)."""
    words, lines = [], {}
    for i in range(len(data['text'])):
        t = unicodedata.normalize('NFC', data['text'][i] or '').strip()
        if not t:
            continue
        try:
            conf = float(data['conf'][i])
        except (TypeError, ValueError):
            conf = -1
        key = (data['block_num'][i], data['par_num'][i], data['line_num'][i])
        line = lines.setdefault(key, len(lines))
        words.append(Word(t, conf, data['left'][i], data['top'][i], data['width'][i], data['height'][i], line))
    pr.words = words
    parts, offsets, pos, last_line = [], [], 0, None
    for idx, w in enumerate(words):
        sep = '' if last_line is None else ('\n' if w.line != last_line else ' ')
        parts.append(sep)
        pos += len(sep)
        parts.append(w.text)
        offsets.append((pos, pos + len(w.text), idx))
        pos += len(w.text)
        last_line = w.line
    pr.text = ''.join(parts)
    pr.offsets = offsets
    confs = [w.conf for w in words if w.conf >= 0]
    pr.mean_conf = round(sum(confs) / len(confs), 1) if confs else 0.0
    pr.engine = 'tesseract'
    pr.status = 'ok'


def ocr_image(image_path, file_name, page_no, lang=None, alt_lang=None):
    """OCR một trang: thử góc xoay/phóng to khi cần, trả PageRead có từ + tọa độ + độ tin cậy.
    alt_lang: đọc thêm một lượt bằng ngôn ngữ phụ trên cùng ảnh đã xoay (pr.alt) — GCN dùng 'vie' cho chữ có dấu
    nhưng 'vie+eng' đọc số (tờ bản đồ, số phát hành) ổn hơn; parser lấy số từ pr.alt khi bản chính thiếu."""
    lang = lang or config.TESSERACT_LANG
    pr = PageRead(file=file_name, page=page_no, image=str(image_path))
    img = Image.open(image_path)
    pr.width, pr.height = img.size
    if not tesseract_available():
        pr.status, pr.engine, pr.error = 'thieu_engine', 'none', 'Chưa cài Tesseract hoặc thiếu vie.traineddata'
        return pr
    pt = _pytesseract()
    try:
        base = ImageOps.autocontrast(ImageOps.exif_transpose(img).convert('L'))
        cfg = f'{_tessdata_arg()} --psm 6'.strip()

        def run(im):
            d = pt.image_to_data(im, lang=lang, config=cfg, output_type=pt.Output.DICT)
            # Điểm = số "từ thật" (độ tin cậy cao, ≥3 ký tự chữ/số); trang xoay sai sinh rác có ít từ như vậy
            score = sum(1 for c, t in zip(d['conf'], d['text'])
                        if float(c) >= 75 and len(re.sub(r'[^\w]', '', str(t))) >= 3)
            return d, score

        # Thử góc 0; nếu ít từ thật thử 180/90/270 và phóng to 1.5x, giữ kết quả tốt nhất (không tin OSD mù)
        best = (run(base), 0, 1.0)
        if best[0][1] < GOOD_WORDS_ENOUGH:
            for rot in (180, 90, 270):
                cand = (run(base.rotate(rot, expand=True)), rot, 1.0)
                if cand[0][1] > best[0][1] * 1.3:
                    best = cand
        if best[0][1] < GOOD_WORDS_ENOUGH:
            turned = base.rotate(best[1], expand=True) if best[1] else base
            for sc in (1.5, 0.5):      # ảnh chụp mờ: phóng to hoặc thu nhỏ đôi khi đọc tốt hơn
                resized = turned.resize((int(turned.width * sc), int(turned.height * sc)), Image.LANCZOS)
                cand = (run(resized), best[1], sc)
                if cand[0][1] > best[0][1]:
                    best = cand
        (data, _), pr.rotation, scale = best
        if scale != 1.0:
            for k in ('left', 'top', 'width', 'height'):
                data[k] = [int(v / scale) for v in data[k]]
        data_alt = None
        if alt_lang and alt_lang != lang:
            im_alt = base.rotate(pr.rotation, expand=True) if pr.rotation else base
            if scale != 1.0:
                im_alt = im_alt.resize((int(im_alt.width * scale), int(im_alt.height * scale)), Image.LANCZOS)
            data_alt = pt.image_to_data(im_alt, lang=alt_lang, config=cfg, output_type=pt.Output.DICT)
            if scale != 1.0:
                for k in ('left', 'top', 'width', 'height'):
                    data_alt[k] = [int(v / scale) for v in data_alt[k]]
    except Exception as e:  # noqa: BLE001
        pr.status, pr.engine, pr.error = 'loi', 'tesseract', f'{type(e).__name__}: {e}'
        return pr
    _fill_words(pr, data)
    if data_alt is not None:
        pr.alt = PageRead(file=file_name, page=page_no, image=str(image_path), width=pr.width, height=pr.height,
                          rotation=pr.rotation)
        _fill_words(pr.alt, data_alt)
    return pr


ROT_ANSWER_RE = re.compile(r'(?<!\d)(0|90|180|270)(?!\d)')


def _detect_rotation_tesseract(image_path, max_side=1100):
    """Tesseract đếm từ "chắc" (độ tin cậy ≥ 60) ở 4 hướng trên ảnh thu nhỏ; xoay khi hướng tốt nhất ≥ 15 từ và gấp đôi hướng gốc.
    Chỉ dùng khi config.ROTATE_DETECT = 'tesseract' và TESSERACT_ENABLED."""
    try:
        pt = _pytesseract()
        cfg = f'{_tessdata_arg()} --psm 6'.strip()
        with Image.open(image_path) as im0:
            im = im0.convert('L')
            im.thumbnail((max_side, max_side))

        def sure_words(img):
            d = pt.image_to_data(img, lang=config.TESSERACT_LANG_GCN or 'vie', config=cfg, output_type=pt.Output.DICT)
            return sum(1 for c, t in zip(d['conf'], d['text']) if t and len(t.strip()) >= 2 and float(c) >= 60)

        n = {r: sure_words(im.rotate(r, expand=True) if r else im) for r in (0, 90, 180, 270)}
        best = max(n, key=n.get)
        if best and n[best] >= 15 and n[best] >= 2 * max(n[0], 1):
            return best
    except Exception:  # noqa: BLE001
        pass
    return 0


def frame_orientation(frame, w, h):
    """Hướng dòng chữ của trang theo khung RapidOCR (toa_do.row_frames, tọa độ 0–1 theo ảnh rộng w, cao h): 'ngang' (trang đứng 0° / 180°)
    khi ≥ 5 khung dài ngang (rộng ≥ 2 × cao) và gấp ≥ 4 lần số khung dựng đứng, 'doc' (90° / 270°) ngược lại; còn lại None (không chắc).
    RapidOCR không phân biệt 0° với 180° — câu hỏi hướng vẫn do model trả lời (nhan_goc_nho)."""
    ngang = read = 0
    for k in frame or ():
        rong, report = (float(k[3]) - float(k[1])) * w, (float(k[4]) - float(k[2])) * h
        if rong >= 2 * report:
            ngang += 1
        elif report >= 2 * rong:
            read += 1
    if ngang >= 5 and ngang >= 4 * read:
        return 'ngang'
    if read >= 5 and read >= 4 * ngang:
        return 'doc'
    return None


def recognize_small_corner(corner, orientation):
    """Góc model nhỏ trả lời (None = không đọc được) chỉ được nhận khi cùng hướng với khung RapidOCR: 0 / 180 ↔ 'ngang', 90 / 270 ↔ 'doc'
    (config.LLM_SMALL_MODEL) — model nhỏ trả "0" cho trang quét nằm ngang thì bị bắt, model chính hỏi lại."""
    return corner is not None and orientation is not None and orientation == ('ngang' if corner in (0, 180) else 'doc')


def _page_orientation(image_path):
    """huong_khung của ảnh trang (chưa xoay); không có RapidOCR / lỗi → None."""
    try:
        from ocr import toa_do
        if not toa_do.has_rapidocr():
            return None
        with Image.open(image_path) as im0:
            img = ImageOps.exif_transpose(im0).convert('RGB')
        return frame_orientation(toa_do.row_frames(img), *img.size)
    except Exception:  # noqa: BLE001 — không có tín hiệu thì model chính hỏi như cũ
        return None


def _detect_rotation_llm(image_path, ask=None, image_type=None):
    """Hỏi model (ảnh nhỏ 600 px, câu PROMPT_GOC) chữ đang nằm hướng nào → góc PIL để dựng thẳng; không trả lời được → 0.
    Thử 22/10/2026: trang chữ in quay 90° → trả '270' đúng, 6 s. config.LLM_SMALL_MODEL (PC-8 bước hai, tắt sẵn): chỉ khi RapidOCR cho tín
    hiệu hướng dòng chữ (_huong_trang) mới hỏi model nhỏ, và chỉ nhận góc của nó khi cùng hướng đó (nhan_goc_nho); không có tín hiệu,
    trả lời không có góc hay ngược hướng → model chính hỏi như cũ. loai_anh: loại ảnh gửi đi (llm_ocr.transcribe, config.LLM_SEND_ALLOWED)."""
    try:
        if ask is None:
            from ocr import llm_ocr

            def ask(pth):
                small = getattr(config, 'LLM_SMALL_MODEL', '')
                if small and (orientation := _page_orientation(pth)):
                    t = llm_ocr.transcribe(pth, prompt=llm_ocr.CORNER_PROMPT, max_side=600, model=small, image_type=image_type)[0]
                    m = ROT_ANSWER_RE.search((t or '').strip())
                    if recognize_small_corner(int(m.group(1)) % 360 if m else None, orientation):
                        return t
                return llm_ocr.transcribe(pth, prompt=llm_ocr.CORNER_PROMPT, max_side=600, image_type=image_type)[0]
        m = ROT_ANSWER_RE.search((ask(image_path) or '').strip())
        return int(m.group(1)) % 360 if m else 0
    except Exception:  # noqa: BLE001
        return 0


def detect_rotation(image_path, ask=None, image_type=None):
    """Góc PIL (ngược chiều kim đồng hồ) cần xoay để trang đứng thẳng, theo config.ROTATE_DETECT: 'llm' (mặc định, không cần
    Tesseract), 'tesseract' (chỉ khi TESSERACT_ENABLED), 'off' → 0. Lý do: trang quét xoay ngang là chỗ LLM bịa tên, ngày, số
    nhiều nhất (đợt 22/10/2026) nên phải dựng thẳng trước khi gửi. loai_anh: loại ảnh khi hỏi model (config.LLM_SEND_ALLOWED)."""
    mode = getattr(config, 'ROTATE_DETECT', 'llm')
    if mode == 'tesseract' and getattr(config, 'TESSERACT_ENABLED', False):
        return _detect_rotation_tesseract(image_path)
    if mode == 'llm':
        return _detect_rotation_llm(image_path, ask, image_type)
    return 0


SIGNING_DATE_LABEL_PATTERN = re.compile(r'ng[a-z]y[\s.:,]*\S{0,4}[\s.:,]*th[a-z]{1,3}ng[\s.:,]*\S{0,4}[\s.:,]*n[a-z]m')


def _has_handwriting_line(text):
    """Trang GCN có dòng ngày ký / số vào sổ (chữ viết tay) → đáng gọi thêm lượt đọc lại tập trung."""
    ft = fold(text or '')
    return bool(SIGNING_DATE_LABEL_PATTERN.search(ft)) or 'vao so' in ft


def split_card_qr(string):
    """Chuỗi mã QR của CCCD ('số|CMND cũ|họ tên|ngày sinh ddmmyyyy|giới tính|địa chỉ|…') → dict hoặc None (không phải QR CCCD) — như
    may_chu.cccd.parse_qr."""
    p = [x.strip() for x in str(string or '').split('|')]
    if len(p) < 3 or not re.fullmatch(r'[0-9]{12}', p[0]) or not p[2]:
        return None
    ns = p[3] if len(p) > 3 else ''
    if re.fullmatch(r'[0-9]{8}', ns):
        ns = f'{ns[:2]}/{ns[2:4]}/{ns[4:]}'
    return {'so': p[0], 'ho_ten': ' '.join(p[2].split()), 'ngay_sinh': ns, 'gioi_tinh': p[4] if len(p) > 4 else '',
            'dia_chi': p[5] if len(p) > 5 else ''}


def qr_text(q):
    """Văn bản trang thẻ dựng từ mã QR — cùng nhãn như model chép mặt trước, để parse_gt_page đọc như trang LLM."""
    return ('CĂN CƯỚC CÔNG DÂN (đọc từ mã QR)\n'
            f'Số / No.: {q["so"]}\n'
            'Họ và tên / Full name:\n'
            f'{q["ho_ten"].upper()}\n'
            f'Ngày sinh / Date of birth: {q["ngay_sinh"]}\n'
            f'Giới tính / Sex: {q["gioi_tinh"]}\n'
            f'Nơi thường trú / Place of residence: {q["dia_chi"]}')


def page_card_qr(image_path):
    """Trang GT (ảnh trang ~300 dpi) → văn bản thẻ dựng từ mã QR CCCD (van_ban_qr), hoặc None khi phải gửi model: chỉ khi trên trang
    giải được ĐÚNG MỘT mã QR CCCD (cùng số thì tính một), mã đó 7 trường (thẻ gắn chip 2021: mã in ở mặt trước, cùng địa chỉ thường
    trú) và không có mã nào thấy mà không giải được (config.LLM_QR_CARD, 28/11/2026). Mã 11 trường (thẻ căn cước 2024, mã ở mặt sau)
    thì model vẫn đọc: dựng thành mặt trước làm thẻ lặp với mặt trước ở trang khác và mất địa chỉ mặt sau (đo trên hồ sơ thật, ô L).
    zxing-cpp chưa cài / ảnh lỗi → None."""
    try:
        import zxingcpp
        with Image.open(image_path) as im:
            res = zxingcpp.read_barcodes(im.convert('L'), formats=zxingcpp.BarcodeFormat.QRCode, return_errors=True)
    except Exception:  # noqa: BLE001 — không có thư viện / ảnh lạ: model đọc như cũ
        return None
    if any(not r.valid for r in res):
        return None
    qs = {q['so']: (q, r.text.count('|') + 1) for r in res if (q := split_card_qr(r.text))}
    if len(qs) != 1:
        return None
    q, field_number = next(iter(qs.values()))
    return qr_text(q) if field_number == 7 else None


def certain_card(text, file='', page=0):
    """Ngưỡng giữ văn bản trang GT do model nhỏ đọc (config.LLM_SMALL_MODEL, PC-8 bước hai): không có chỗ "[không đọc được]", có ít nhất
    một mặt thẻ (parse_gt_page) và mặt nào cũng có số 12 chữ số tự kiểm được — mặt sau: MRZ qua số kiểm (mrz.so_kiem_hop_le); mặt trước:
    có họ tên, ngày sinh (đủ ngày) và giới tính, chữ số thứ 4 của số (giới tính + thế kỷ sinh: 0 / 1 = nam / nữ sinh 1900–1999, 2 / 3 =
    2000–2099…) và chữ số 5–6 (hai số cuối năm sinh) khớp hai ô đó. Không đạt → model chính đọc lại trang (thẻ CMND 9 số, mặt sau không
    MRZ, trang chỉ có chữ khác, số lệch giới tính / năm sinh đều đọc lại)."""
    if not text or '[khong doc duoc]' in fold(text):
        return False
    cards = parse_id_doc_page(PageRead(file=file, page=page, status='ok', text=text))

    def land(c):
        number = str(c['so_dinh_danh'].get('value') or '')
        if not re.fullmatch(r'[0-9]{12}', number):
            return False
        if c['mat'] == 'sau':
            return bool((c.get('mrz') or {}).get('so_kiem_hop_le'))
        ns, id_doc = c['ngay_sinh'].get('value'), c['gioi_tinh'].get('value')
        if not (c['ho_ten'].get('value') and isinstance(ns, date) and id_doc in ('Nam', 'Nữ')):
            return False
        return number[3] == str((ns.year // 100 - 19) % 5 * 2 + (id_doc == 'Nữ')) and number[4:6] == f'{ns.year % 100:02d}'
    return bool(cards) and all(land(c) for c in cards)


HANDWRITING_RATIO = 2.0                # dải cắt của lượt đọc lại viết tay: thêm trên / dưới dòng RapidOCR bằng 2 chiều cao dòng (chữ viết tay lệch dòng in)
HANDWRITING_GAP = 12                # px trắng giữa hai dải ghép
# Dòng RapidOCR mang nhãn — chịu được RapidOCR rụng chữ có dấu ("Số vào sổ cấp" → "S vào s cp", "ngày" → "ngy") mà không khớp dòng
# khác: dòng ngày ký là "<địa danh>, ngày … tháng … năm" (có dấu phẩy trước "ngày" — không lấy "sinh ngày", "ngày cấp"); dòng vào sổ là
# "Số vào sổ …" hay "Vào sổ cấp …" (không lấy "vào sử dụng")
SIGNING_DATE_LINE_PATTERN = re.compile(r',\s*ng[a-z]?y[\s.:,]*\S{0,4}[\s.:,]*th[a-z]{0,3}ng[\s.:,]*\S{0,4}[\s.:,]*n[a-z]?m')
REGISTER_ENTRY_LINE_PATTERN = re.compile(r'\bs[o0]?\s*vao\s*s[o0]?\b|\bvao\s*s[o0]?\s*c[a-z]{0,2}p\b')


def handwriting_band(frame, text):
    """Các dải ngang (y0, y1) 0–1 cần gửi cho lượt đọc lại dòng viết tay (config.LLM_CROP_HANDWRITING_REGION, PC-8 bước hai): mỗi dòng
    RapidOCR (khung = toa_do.row_frames: [[chữ, x0, y0, x1, y1, điểm], …]) mang nhãn dòng ngày ký (DONG_NGAY_KY_F) hay "vào sổ"
    (DONG_VAO_SO_F) thành một dải nới VIET_TAY_LE chiều cao dòng mỗi phía, dải chồng nhau gộp lại, xếp từ trên xuống. Nhãn nào lượt đọc
    cả trang (text: NGAY_KY_LABEL_F / "vao so") thấy mà khung không có dòng nào mang nó → None (gửi cả trang như cũ — không để model mất
    dòng cần đọc)."""
    ft = fold(text or '')
    land = []
    for need, match in ((SIGNING_DATE_LABEL_PATTERN.search(ft), SIGNING_DATE_LINE_PATTERN.search), ('vao so' in ft, REGISTER_ENTRY_LINE_PATTERN.search)):
        if not need:
            continue
        valid = [k for k in frame or () if match(fold(str(k[0])))]
        if not valid:
            return None
        for k in valid:
            h = float(k[4]) - float(k[2])
            land.append([max(0.0, float(k[2]) - HANDWRITING_RATIO * h), min(1.0, float(k[4]) + HANDWRITING_RATIO * h)])
    if not land:
        return None
    land.sort()
    gop = [land[0]]
    for a, b in land[1:]:
        if a <= gop[-1][1]:
            gop[-1][1] = max(gop[-1][1], b)
        else:
            gop.append([a, b])
    return [(a, b) for a, b in gop]


def full_crop_band(text, t2):
    """Lượt đọc lại bằng dải cắt cho đủ dòng: lượt đọc cả trang (text) có dòng ngày ký thì t2 phải khớp NGAY_CAP_F (đủ ngày / tháng /
    năm bằng số), có "vào sổ" thì t2 phải khớp SO_VAO_SO_F. Không đủ (kể cả "[không đọc được]") → llm_page gửi lại cả trang."""
    ft, f2 = fold(text or ''), fold(t2 or '')
    if not f2:
        return False
    if SIGNING_DATE_LABEL_PATTERN.search(ft) and not ISSUE_DATE_PATTERN.search(f2):
        return False
    return not ('vao so' in ft and not REGISTER_NUMBER_PATTERN.search(f2))


def band_image(img, land):
    """Ghép các dải (dai_viet_tay) của ảnh trang thành một ảnh: cả bề ngang, hàng y từ sàn(y0 × cao) tới trần(y1 × cao), cách nhau
    VIET_TAY_KHE px trắng."""
    import math
    w, h = img.size
    part = [img.crop((0, int(a * h), w, max(int(a * h) + 1, min(h, math.ceil(b * h))))) for a, b in land]
    out = Image.new('RGB', (w, sum(p.height for p in part) + HANDWRITING_GAP * (len(part) - 1)), (255, 255, 255))
    y = 0
    for p in part:
        out.paste(p, (0, y))
        y += p.height + HANDWRITING_GAP
    return out


def _handwriting_region(image_path, rotation, text, max_side=None):
    """Ảnh dải cắt cho lượt đọc lại dòng viết tay (config.LLM_CROP_HANDWRITING_REGION): trang dựng thẳng theo rotation, thu về đúng tỉ lệ
    ảnh trang gửi model (cạnh dài ≤ max_side / config.LLM_MAX_SIDE — chữ không nhỏ hơn lượt đọc cả trang), RapidOCR tìm dòng
    (toa_do.row_frames), ghép dải (anh_dai) → đường dẫn PNG cạnh ảnh trang (`<tên>_viet_tay.png`, thư mục tạm của hồ sơ). Không có
    RapidOCR, không tìm thấy dòng (dai_viet_tay None), lỗi bất kỳ → None: gửi cả trang như cũ."""
    try:
        from ocr import toa_do
        if not toa_do.has_rapidocr():
            return None
        with Image.open(image_path) as im0:
            img = ImageOps.exif_transpose(im0).convert('RGB')
        if rotation:
            img = img.rotate(rotation, expand=True)
        land = handwriting_band(toa_do.row_frames(img), text)
        if not land:
            return None
        limit = int(max_side or config.LLM_MAX_SIDE)
        if max(img.size) > limit:                      # như llm_ocr._image_payload
            r = limit / max(img.size)
            img = img.resize((int(img.width * r), int(img.height * r)), Image.LANCZOS)
        out = Path(image_path).with_name(Path(image_path).stem + '_viet_tay.png')
        band_image(img, land).save(out)
        return str(out)
    except Exception:  # noqa: BLE001 — dải cắt chỉ để bớt token: lỗi thì gửi cả trang
        return None


def llm_page(image_path, file_name, page_no, transcribe=None, reread_handwriting=True, max_side=None, read_small=False, image_type=None):
    """OCR một trang bằng LLM (ocr.llm_ocr). Trả PageRead không có tọa độ từ (rotation = góc đã xoay trước khi gửi);
    None nếu mọi nhà cung cấp lỗi. doc_lai_viet_tay=False: không gọi lượt đọc lại dòng viết tay (trang GT — xem read_pdf); max_side:
    cạnh dài ảnh của lượt đọc trang (None = config.LLM_MAX_SIDE). doc_nho=True (trang GT của Bước 4) và có config.LLM_SMALL_MODEL: model
    nhỏ đọc trước, văn bản không đạt the_chac → model chính đọc lại (log thêm "model nhỏ chưa chắc"). loai_anh: loại ảnh của trang cho mọi
    lượt gửi model của trang (hỏi hướng, đọc, đọc lại viết tay — kể cả dải cắt: một phần của cùng trang), xem llm_ocr.transcribe."""
    from ocr import llm_ocr   # import muộn: module này không cần khi chỉ dùng Tesseract
    t0 = time.time()
    rot = 0
    if getattr(config, 'LLM_AUTO_ROTATE', True):
        # transcribe giả (test) không hỏi hướng được → coi như 0
        rot = detect_rotation(image_path, ask=None if transcribe is None else (lambda _p: None), image_type=image_type)
    fn = transcribe or partial(llm_ocr.transcribe, image_type=image_type)
    kw = {k: v for k, v in (('rotation', rot), ('max_side', max_side)) if v}
    small = getattr(config, 'LLM_SMALL_MODEL', '') if read_small else ''
    text, standalone = None, False
    if small:
        text, how = fn(image_path, model=small, **kw)
        if text is None or not certain_card(unicodedata.normalize('NFC', text.replace('\r', '')), file_name, page_no):
            text, standalone = None, True
    if text is None:
        text, how = fn(image_path, **kw)
    if text is None:                  # một dòng · như trang đọc được (log gom vào khối hồ sơ); dòng ✗ của hồ sơ in ở Bước 4 (31/10/2026)
        print(f'   · {file_name} trang {page_no}: {time.time() - t0:.1f}s ✗ LLM không đọc được — '
              f'{llm_ocr.describe_cause(llm_ocr.cause(how), [how])}', flush=True)
        return None, how
    with Image.open(image_path) as im:
        w, h = im.size
    # Text model trả về NFC (model có thể chép dấu rời; fold() không chuẩn hóa được vì phải giữ độ dài)
    text = unicodedata.normalize('NFC', text.replace('\r', ''))
    pr = PageRead(file=file_name, page=page_no, image=str(image_path), width=w, height=h, engine=how, status='ok',
                  text=text, mean_conf=0.0, rotation=rot)
    pr.offsets = []
    # Lượt đọc lại dòng viết tay (ngày ký, số vào sổ) bằng câu lệnh tập trung — chỉ trang GCN có các nhãn đó
    # config.LLM_CROP_HANDWRITING_REGION (PC-8 bước hai, tắt sẵn): chỉ gửi dải cắt quanh hai dòng đó (_vung_viet_tay), không được thì cả trang
    region, cut = None, ''
    if transcribe is None and reread_handwriting and getattr(config, 'LLM_REREAD_HANDWRITING', False) and _has_handwriting_line(text):
        if getattr(config, 'LLM_CROP_HANDWRITING_REGION', False):
            region = _handwriting_region(image_path, rot, text, max_side)
        t2 = None
        if region:
            t2, _ = llm_ocr.transcribe(region, prompt=llm_ocr.HANDWRITING_PROMPT, max_side=max_side, image_type=image_type)
            cut = ' (dải cắt)'
            if not full_crop_band(text, t2):          # dải cắt không cho đủ dòng cần đọc → gửi lại cả trang như cũ
                t2, region, cut = None, None, ' (dải cắt chưa đủ, đọc lại cả trang)'
        if not region:
            t2, _ = llm_ocr.transcribe(image_path, rotation=rot, prompt=llm_ocr.HANDWRITING_PROMPT, max_side=max_side, image_type=image_type)
        pr.text_focus = unicodedata.normalize('NFC', (t2 or '').replace('\r', ''))
    print(f'   · {file_name} trang {page_no}: {time.time() - t0:.1f}s {how}' + (' (model nhỏ chưa chắc, model chính đọc lại)' if standalone else '')
          + (f', xoay {rot}°' if rot else '')
          + ((' + đọc lại dòng viết tay' + cut) if pr.text_focus else ''), flush=True)
    return pr, ''


def read_pdf(pdf_path, image_dir, lang=None, alt_lang=None, engine=None, transcribe=None, reread_handwriting=True, max_side=None,
             card_qr=False, read_small=False, image_type=None):
    """Đọc toàn bộ trang: text layer nếu có chữ, còn lại OCR (engine 'llm' → Gemini/OpenAI, lỗi thì Tesseract;
    'tesseract' → Tesseract). Trả danh sách PageRead theo trang. doc_lai_viet_tay=False (file GT của Bước 4, 28/11/2026): không gọi
    lượt đọc lại dòng viết tay — chỉ phần đọc GCN dùng text_focus, mà thẻ CCCD có nhãn "Ngày, tháng, năm sinh" nên trước đây trang
    GT nào cũng bị gửi thêm một lần ảnh đủ cỡ vô ích. max_side: cạnh dài ảnh gửi model (None = config.LLM_MAX_SIDE; Bước 4: file GT
    config.LLM_MAX_SIDE_GT, file GCN config.LLM_MAX_SIDE_GCN). qr_the=True (file GT của Bước 4 khi bật config.LLM_QR_CARD): trang có
    đúng một mã QR CCCD đọc được trên máy thì lấy văn bản thẻ từ mã (engine 'qr'), không gửi model (qr_the_trang). doc_nho=True (file
    GT của Bước 4): có config.LLM_SMALL_MODEL thì model nhỏ đọc trang trước (llm_page). loai_anh: loại ảnh của file khi gửi model ('gcn', 'gt',
    'don' — config.LLM_IMAGE_KIND). Loại không có trong config.LLM_SEND_ALLOWED (hay không ghi): không gửi trang nào, một dòng log cho cả file,
    trang cần OCR ghi status 'chan' — không phải "chưa OCR": OCR mới không gửi lại, người kiểm đọc ảnh và nhập tay."""
    engine = engine or config.OCR_ENGINE
    name = Path(pdf_path).name
    pages = []
    rendered = render_pdf(pdf_path, image_dir)
    layers = text_layer(pdf_path)

    def _layer(page_no):
        return layers[page_no - 1] if page_no - 1 < len(layers) else ''

    llm_results, qr = {}, {}
    need = [(page_no, image_path) for page_no, image_path, _, _ in rendered if len(_layer(page_no)) < 40]
    if engine == 'llm' and card_qr:                     # trang thẻ có mã QR CCCD đọc được trên máy: không gửi model (qr_the_trang)
        for page_no, image_path in need:
            t0 = time.time()
            if (t := page_card_qr(image_path)) is not None:
                qr[page_no] = t
                print(f'   · {name} trang {page_no}: {time.time() - t0:.1f}s mã QR thẻ, không gửi model', flush=True)
        need = [x for x in need if x[0] not in qr]
    block = ''
    # cổng loại ảnh (BM-10) kiểm một lần cho cả file, sau mã QR thẻ (trang đó không gửi): bị chặn thì không gọi llm_page
    if engine == 'llm' and need and transcribe is None:
        from ocr import llm_ocr
        if block := llm_ocr.block_reason(image_type):
            llm_ocr.record_block(block)
            print(f'   · {name}: {len(need)} trang không gửi model — {block}', flush=True)
            llm_results = {p: (None, block) for p, _ in need}
            need = []
    if engine == 'llm' and need:
        # Gọi LLM chủ yếu là chờ mạng → các trang của một file gửi cùng lúc (config.LLM_PAGE_WORKERS luồng),
        # kết quả vẫn ghép theo đúng thứ tự trang
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=max(1, int(getattr(config, 'LLM_PAGE_WORKERS', 1)))) as ex:
            llm_results = dict(zip([p for p, _ in need],
                                   ex.map(lambda a: llm_page(a[1], name, a[0], transcribe, reread_handwriting, max_side, read_small, image_type), need)))
    for page_no, image_path, w, h in rendered:
        layer = _layer(page_no)
        if len(layer) >= 40:
            pages.append(PageRead(file=name, page=page_no, image=image_path, width=w, height=h,
                                  engine='text-layer', status='ok', text=layer, mean_conf=100.0))
            continue
        if page_no in qr:
            pages.append(PageRead(file=name, page=page_no, image=image_path, width=w, height=h, engine='qr', status='ok',
                                  text=qr[page_no]))
            continue
        if engine == 'llm':
            pr, why = llm_results[page_no]
            if pr is not None:
                pages.append(pr)
                continue
            if block:                                   # loại ảnh không được gửi: không dự phòng, không tính là chưa OCR
                pages.append(PageRead(file=name, page=page_no, image=image_path, width=w, height=h, engine='none', status='chan',
                                      error=block))
                continue
            if getattr(config, 'TESSERACT_ENABLED', False):
                pr = ocr_image(image_path, name, page_no, lang, alt_lang)
                pr.engine = 'tesseract (dự phòng)'
                pr.error = f'LLM không đọc được, dùng Tesseract: {why}'
            else:                                      # Tesseract tắt: trang ghi "chưa OCR", người vận hành chạy lại
                pr = PageRead(file=name, page=page_no, image=image_path, width=w, height=h, engine='none', status='loi',
                              error=f'LLM không đọc được: {why}')
            pages.append(pr)
            continue
        if not getattr(config, 'TESSERACT_ENABLED', False):
            pages.append(PageRead(file=name, page=page_no, image=image_path, width=w, height=h, engine='none',
                                  status='thieu_engine', error='Tesseract đang tắt (config.TESSERACT_ENABLED)'))
            continue
        pages.append(ocr_image(image_path, name, page_no, lang, alt_lang))
    return pages


# ----------------------------------------------------------------------------
# Tiện ích truy ngược và chuẩn hóa
# ----------------------------------------------------------------------------
def span_source(pr, start, end):
    """Nguồn (file/trang/bbox/độ tin cậy) của một đoạn text [start, end)."""
    idxs = [i for s, e, i in pr.offsets if s < end and e > start]
    if not idxs:
        return {'file': pr.file, 'page': pr.page, 'bbox': None, 'conf': None}
    ws = [pr.words[i] for i in idxs]
    x0, y0 = min(w.x for w in ws), min(w.y for w in ws)
    x1, y1 = max(w.x + w.w for w in ws), max(w.y + w.h for w in ws)
    confs = [w.conf for w in ws if w.conf >= 0]
    conf = round(sum(confs) / len(confs), 1) if confs else None
    return {'file': pr.file, 'page': pr.page, 'bbox': [x0, y0, x1, y1], 'conf': conf}


def field_span(pr, start, end, value=None):
    """Trường lấy theo khoảng [start, end) trên text gốc (tìm trên text đã bỏ dấu vẫn truy được nguyên văn)."""
    raw = pr.text[start:end].strip()
    src = span_source(pr, start, end)
    if not raw:
        status = 'trong'
    elif src.get('conf') is not None and src['conf'] < MIN_CONF_OK:
        status = 'mo'
    else:
        status = 'doc_duoc'
    return {'raw': raw, 'value': value if value is not None else raw, 'src': src, 'status': status}


def empty_field(pr=None, note=''):
    src = {'file': pr.file, 'page': pr.page, 'bbox': None, 'conf': None} if pr else None
    return {'raw': '', 'value': '', 'src': src, 'status': 'trong', 'note': note}


@loi_rust.choose('strip_accents')
def strip_accents(s):
    s = unicodedata.normalize('NFD', s)
    s = ''.join(c for c in s if unicodedata.category(c) != 'Mn')
    return s.replace('Đ', 'D').replace('đ', 'd')


@loi_rust.choose('fold')
def fold(s):
    """Bỏ dấu + chữ thường, GIỮ NGUYÊN độ dài ký tự để offset khớp text gốc (nhãn OCR hay mất dấu)."""
    out = []
    for ch in s:
        base = strip_accents(ch)
        out.append((base if len(base) == 1 else ch).lower())
    return ''.join(out)


@loi_rust.choose('norm_name')
def norm_name(s):
    return re.sub(r'\s+', ' ', strip_accents(s or '')).strip().upper()


def parse_date(raw):
    """'02/11/1974' → date; chỉ năm hoặc tháng/năm → None (ghi raw, không đoán)."""
    m = re.fullmatch(r'\s*(\d{1,2})\s*[/.\-]\s*(\d{1,2})\s*[/.\-]\s*(\d{4})\s*', raw or '')
    if not m:
        return None
    d, open, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
    try:
        return date(y, open, d)
    except ValueError:
        return None


def parse_area(raw):
    """'86,3' / '86.3' / '1.751,1' / '3,863.8' → float. Có cả hai dấu: dấu đứng sau là dấu thập phân ("Tổng diện tích: 3,863.8 m²"
    mẫu 2009 viết kiểu Anh). Chỉ có dấu chấm tách nhóm đúng 3 chữ số ("1.410", "10.080" — bảng mẫu 2003) là dấu hàng nghìn.
    Không đoán khi mơ hồ (nhiều dấu phẩy, nhóm sai cỡ)."""
    s = (raw or '').strip().replace(' ', '')
    if not s:
        return None
    if ',' in s and '.' in s:
        if re.fullmatch(r'\d{1,3}(?:\.\d{3})+,\d+', s):
            s = s.replace('.', '').replace(',', '.')
        elif re.fullmatch(r'\d{1,3}(?:,\d{3})+\.\d+', s):
            s = s.replace(',', '')
        else:
            return None
    elif s.count(',') == 1:
        s = s.replace(',', '.')
    elif re.fullmatch(r'[1-9]\d{0,2}(?:\.\d{3})+', s):
        s = s.replace('.', '')
    elif s.count(',') > 1 or s.count('.') > 1:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _refine_name_vi(pr, field):
    """Thẻ đọc bằng 'vie+eng' cho số/nhãn đúng nhưng tên HOA mất dấu; đọc lại riêng dòng tên bằng 'vie'
    và chỉ nhận khi bỏ dấu thì trùng bản gốc (không đổi chữ, chỉ thêm dấu). Người kiểm vẫn đối chiếu ảnh."""
    bbox = (field.get('src') or {}).get('bbox')
    if not bbox or not field.get('value') or not pr.image or not tesseract_available():
        return
    try:
        img = ImageOps.autocontrast(ImageOps.exif_transpose(Image.open(pr.image)).convert('L'))
        if pr.rotation:
            img = img.rotate(pr.rotation, expand=True)
        x0, y0, x1, y1 = bbox
        pad = max(4, (y1 - y0) // 3)
        crop = img.crop((max(0, x0 - pad), max(0, y0 - pad), min(img.width, x1 + pad), min(img.height, y1 + pad)))
        txt = _pytesseract().image_to_string(crop, lang=config.TESSERACT_LANG_GCN, config=f'{_tessdata_arg()} --psm 7'.strip())
    except Exception:  # noqa: BLE001 — chỉ là bước làm đẹp, lỗi thì giữ bản gốc
        return
    cand = clean_upper_name(txt)
    same = lambda s: strip_accents(s).upper().replace(' ', '')  # noqa: E731
    if cand and cand != field['value'] and same(cand) == same(field['value']):
        field['raw_khong_dau'] = field['value']
        field['value'] = cand
        field['note'] = 'Dấu lấy từ lần đọc lại dòng tên bằng vie; đối chiếu ảnh'


def _clean_addr(s):
    """Dọn địa chỉ thẻ: bỏ hạn dùng "30/05/2029" và nhãn tiếng Anh lọt vào, bỏ mảnh nhiễu 1 ký tự (`, ~, x)."""
    s = re.sub(r'\d{1,2}\s?/\s?\d{1,2}\s?/\s?\d{4}', ' ', s or '')
    s = re.sub(r'(?i)/?\s*place\s*of\s*residence\s*[:.]*', ' ', s)
    toks = [t for t in s.split() if re.search(r'[A-Za-zÀ-ỹĐđ0-9]', t)]     # bỏ mảnh toàn ký hiệu: ` ~ . x- :
    # Nhiễu nền thẻ lọt vào đầu ("S 24, x Ss 1108 Hh1b"): bỏ các mảnh đầu ≤2 ký tự chữ/số không dấu ("S", "24", "x", "Ss")
    while toks and len(re.sub(r'[^A-Za-z0-9]', '', toks[0])) <= 2 and not re.search(r'[À-ỹĐđ]', toks[0]):
        toks.pop(0)
    s = re.sub(r'\s*,\s*', ', ', ' '.join(toks))
    s = re.sub(r'(,\s*)+', ', ', s)
    return s.strip(' ,.:;-')


@loi_rust.choose('clean_upper_name')
def clean_upper_name(s):
    """Giữ các mảnh chữ HOA ≥2 ký tự có nguyên âm (bỏ nhiễu 'Ã', 'S', 'Boe')."""
    s = re.sub(r'[^A-Za-zĐđÀ-ỹ\s]', ' ', s or '')
    toks = [t for t in s.split()
            if len(t) >= 2 and t == t.upper() and re.search(r'[AEIOUYÀ-Ỹ]', t.upper())]
    return ' '.join(toks)


# ----------------------------------------------------------------------------
# GT: căn cước công dân / chứng minh nhân dân
# ----------------------------------------------------------------------------
CARD_HEAD_F = re.compile(r'(can\s*cuoc|citizen\s*identity|chung\s*minh\s*nhan\s*dan|identity\s*card)')
BACK_F = re.compile(r'(idvnm|dac\s*diem\s*nhan\s*dang|personal\s*identification|date,?\s*month,?\s*year|cuc\s*truong)')
DATE_RE = re.compile(r'(\d{1,2}\s?[/.\-]\s?\d{1,2}\s?[/.\-]\s?\d{4})')


def _segments(pr):
    """Cắt text trang thành các đoạn theo tiêu đề thẻ (nhiều thẻ trên một trang)."""
    ft = fold(pr.text)
    heads = [m.start() for m in CARD_HEAD_F.finditer(ft)]
    starts = []
    for h in heads:
        if not starts or h - starts[-1] > 250:
            starts.append(h)
    if not starts:
        return [(0, len(pr.text))]
    segs = []
    for i, s in enumerate(starts):
        b = 0 if i == 0 else s          # phần trước tiêu đề đầu (quốc hiệu, nhiễu) gộp vào thẻ đầu
        e = starts[i + 1] if i + 1 < len(starts) else len(pr.text)
        segs.append((b, e))
    return segs


def _mrz(seg):
    """Đọc MRZ mặt sau: số định danh 12 số (12 số cuối sau IDVNM), ngày sinh YYMMDD, giới tính, tên không dấu."""
    out = {}
    m = re.search(r'IDVNM([^<\n]{15,40})', seg)
    if m:
        digits = re.sub(r'[OoUDQ]', '0', m.group(1))
        digits = re.sub(r'\D', '', digits)
        if len(digits) >= 12:
            out['so'] = digits[-12:]
            # MRZ TD1: số giấy 9 số + 1 số kiểm (trọng số 7,3,1) + số định danh 12 số; số giấy = 9 số cuối của định danh
            if len(digits) >= 22:
                read, chk = digits[-22:-13], digits[-13]
                s = sum(int(d) * w for d, w in zip(read, [7, 3, 1] * 3))
                out['so_kiem_hop_le'] = (str(s % 10) == chk) and out['so'].endswith(read)
    m = re.search(r'(?<!\d)(\d{6})\d?\s?([MF])\s?(\d{6})', seg)
    if m:
        yy, mm, dd = int(m.group(1)[:2]), int(m.group(1)[2:4]), int(m.group(1)[4:])
        year = 1900 + yy if yy > (datetime.now(timezone(timedelta(hours=7))).date().year % 100) else 2000 + yy
        try:
            out['ngay_sinh'] = date(year, mm, dd)
        except ValueError:
            pass
        out['gioi_tinh'] = 'Nam' if m.group(2) == 'M' else 'Nữ'
    m = re.search(r'\n([A-Z]{2,}<<[A-Z<]{2,})', seg)
    if m:
        out['ten_khong_dau'] = re.sub(r'<+', ' ', m.group(1)).strip()
    return out


@loi_rust.choose('parse_gt_page')
def parse_id_doc_page(pr):
    """→ danh sách thẻ (mặt trước/mặt sau) đọc được trên trang."""
    cards = []
    if pr.status != 'ok':
        return cards
    for s, e in _segments(pr):
        seg = pr.text[s:e]
        fs = fold(seg)
        has_front_labels = bool(re.search(r'(ho\s*va\s*ten|full\s*name|ngay\s*sinh|date\s*of\s*bi)', fs))
        is_back = bool(BACK_F.search(fs)) and not has_front_labels
        card = {'mat': 'sau' if is_back else 'truoc', 'page': pr.page, 'file': pr.file, 'span': [s, e]}

        def mk(m, group=1, value=None):
            if not m:
                return empty_field(pr)
            return field_span(pr, s + m.start(group), s + m.end(group), value)

        if is_back:
            mrz = _mrz(seg)
            card['mrz'] = mrz
            card['so_dinh_danh'] = {'raw': mrz.get('so', ''), 'value': mrz.get('so', ''),
                                    'src': {'file': pr.file, 'page': pr.page, 'bbox': None, 'conf': None},
                                    'status': 'mo' if mrz.get('so') else 'trong'}
            card['loai_giay'] = 'Căn cước công dân' if mrz.get('so') else ''
            for k in ('ho_ten', 'ngay_sinh', 'gioi_tinh', 'thuong_tru', 'han_su_dung'):
                card[k] = empty_field(pr)
            # Căn cước mẫu 2024: "Nơi cư trú / Place of residence" in ở mặt sau (trước mục nơi đăng ký khai sinh)
            mres = re.search(r'noi\s*cu\s*tru\s*[:.]*\s*(?:/?\s*place\s*of\s*residence\s*[:.]*\s*)?'
                             r'(.+?)(?=\s*(?:noi\s*dang\s*ky|place\s*of\s*birth|ngay,?\s*thang|date\s*of\s*issue|$))', fs, re.DOTALL)
            if mres:
                card['thuong_tru'] = mk(mres, 1, _clean_addr(re.sub(r'\s*\n\s*', ', ', seg[mres.start(1):mres.end(1)].strip()).strip(' ,')))
            cards.append(card)
            continue

        # Số định danh: sau nhãn No/Số (chấp nhận 9–12 số, thiếu số sẽ bị cảnh báo), sau đó 12 số bất kỳ
        m = (re.search(r'(?:no|so|s6)\s*[:/.]*\s*(\d{9,12})', fs)
             or re.search(r'(?<!\d)(\d{12})(?!\d)', fs))
        card['so_dinh_danh'] = mk(m)
        if m and len(m.group(1)) == 12:
            card['loai_giay'] = 'Căn cước công dân'
        elif m and len(m.group(1)) == 9:
            card['loai_giay'] = 'Chứng minh nhân dân'
        else:
            card['loai_giay'] = ''
        # Họ tên: dòng sau nhãn; nếu không có nhãn thì dòng chữ hoa giữa số định danh và ngày sinh
        m = re.search(r'(?:full\s*name|ho\s*va\s*ten|ho\s*ten)[^\n]*\n\s*([^\n]+)', fs)
        if not m and card['so_dinh_danh']['raw']:
            start = fs.find(card['so_dinh_danh']['raw'])
            stop = re.search(r'(ngay\s*sinh|date\s*of\s*bi)', fs[start:])
            window = fs[start:start + (stop.start() if stop else 200)]
            mm = None
            for lm in re.finditer(r'\n\s*([^\n]+)', window):
                if clean_upper_name(seg[start + lm.start(1):start + lm.end(1)]).count(' ') >= 1:
                    mm = lm
                    break
            if mm:
                m = _Shift(mm, start)
        name_val = clean_upper_name(seg[m.start(1):m.end(1)]) if m else ''
        card['ho_ten'] = mk(m, 1, name_val)
        _refine_name_vi(pr, card['ho_ten'])
        # Ngày sinh
        # mẫu 2024 in "Ngày, tháng, năm sinh / Date of birth:  Giới tính / Sex:" rồi giá trị ở dòng dưới → cho phép qua dòng
        m = re.search(r'(?:bi[rt]th|sinh)[^\d]{0,40}?' + DATE_RE.pattern, fs)
        card['ngay_sinh'] = mk(m, 1, parse_date(m.group(1)) if m else '')
        # Giới tính (mẫu 2024: "Sex:\n05/09/1987 Nam")
        m = (re.search(r'(?:sex|gioi\s*tinh|gi[oó]i\s*t[ií]nh)x?\s*[:.]*\s*(nam|nu)\b', fs)
             or re.search(r'(?:sex|gioi\s*tinh)\s*[:.]*\s*\n[^\n]*?\d{1,2}/\d{1,2}/\d{4}\s+(nam|nu)\b', fs))
        card['gioi_tinh'] = mk(m, 1, ('Nam' if m.group(1) == 'nam' else 'Nữ') if m else '')
        # Nơi thường trú: sau nhãn đến "Có giá trị"/"Date of expiry"/hết đoạn (bỏ dòng CamScanner); LLM có thể chép nhãn
        # tiếng Anh dài "Place of permanent residence". Hai mặt thẻ mẫu 2024 quét chung một trang (mặt sau trước, mặt trước sau →
        # đoạn có nhãn mặt trước): dừng trước "Nơi đăng ký khai sinh / Place of birth" / "Ngày, tháng, năm cấp"
        m = re.search(r'(?:noi\s*thuong\s*tr[uưi]|thuong\s*tr[uưi]|noi\s*cu\s*tru|place\s*of\s*(?:permanent\s*)?residence)\s*[:.]*\s*'
                      r'(?:/?\s*place\s*of\s*(?:permanent\s*)?residence\s*[:.]*\s*)?'
                      r'(.+?)(?=\s*(?:co\s*gia\s*tri|date\s*of|duoc\s*quet|noi\s*dang\s*ky|place\s*of\s*birth|ngay,?\s*thang|$))', fs, re.DOTALL)
        addr = ''
        if m:
            addr = re.sub(r'\s*\n\s*', ', ', seg[m.start(1):m.end(1)].strip()).strip(' ,')
            addr = _clean_addr(addr)
        card['thuong_tru'] = mk(m, 1, addr)
        m = re.search(r'(?:co\s*gia\s*tri\s*den|expiry)[^\d\n]{0,20}' + DATE_RE.pattern, fs)
        card['han_su_dung'] = mk(m, 1, parse_date(m.group(1)) if m else '')
        card['mrz'] = {}
        cards.append(card)
    return cards


class _Shift:
    """Bọc match để dịch offset (dùng khi tìm trong cửa sổ con của text)."""

    def __init__(self, m, base):
        self.m, self.base = m, base

    def group(self, g=0):
        return self.m.group(g)

    def start(self, g=0):
        return self.m.start(g) + self.base

    def end(self, g=0):
        return self.m.end(g) + self.base


def _same_person_number(a, b):
    """Cùng người khi số bằng nhau, hoặc số ngắn hơn (thiếu số) là hậu tố của số kia. Không khớp mờ theo số lệch."""
    if not a or not b:
        return False
    return a == b or (len(a) != len(b) and (a.endswith(b) or b.endswith(a)))


def merge_cards(cards):
    """Ghép mặt trước/mặt sau theo số định danh; thẻ lặp cùng số không sinh thêm người."""
    fronts = [c for c in cards if c['mat'] == 'truoc']
    backs = [c for c in cards if c['mat'] == 'sau']
    persons, orphans = [], []
    used_backs = set()
    for c in fronts:
        sid = c['so_dinh_danh']['value']
        if not sid:
            orphans.append(c)
            continue
        target = next((p for p in persons if _same_person_number(p['_sid'], sid)), None)
        if target is None:
            target = {'_sid': sid, 'fronts': [], 'backs': []}
            persons.append(target)
        target['fronts'].append(c)
    for i, b in enumerate(backs):
        sid = (b.get('mrz') or {}).get('so', '')
        target = next((p for p in persons if _same_person_number(p['_sid'], sid)), None) if sid else None
        if target is None:
            # Không khớp số: ghép mềm với mặt trước ở trang liền trước cùng file chưa có mặt sau,
            # hoặc (mặt sau không đọc được số) với người duy nhất cùng file chưa có mặt sau
            cands = [p for p in persons if p['fronts'] and not p['backs'] and p['fronts'][0]['file'] == b['file']
                     and p['fronts'][-1]['page'] == b['page'] - 1]
            if not cands and not sid:
                cands = [p for p in persons if p['fronts'] and not p['backs'] and p['fronts'][0]['file'] == b['file']]
            if len(cands) == 1:
                target = cands[0]
                b['ghep_mem'] = True
        if target is None:
            target = {'_sid': sid, 'fronts': [], 'backs': []}
            persons.append(target)
        target['backs'].append(b)
        used_backs.add(i)
    out = []
    for p in persons:
        fr = p['fronts']
        best = max(fr, key=lambda c: (c['ho_ten']['status'] == 'doc_duoc', (c['ho_ten']['src'] or {}).get('conf') or 0)) if fr else None
        mrz = next((b['mrz'] for b in p['backs'] if b.get('mrz')), {})
        sid_front = best['so_dinh_danh']['value'] if best else ''
        sid_mrz = mrz.get('so', '')
        if mrz.get('so_kiem_hop_le'):
            sid = sid_mrz                      # MRZ qua số kiểm: tin cậy hơn chữ in mặt trước
        elif len(sid_front) == 12:
            sid = sid_front
        else:
            sid = sid_mrz if len(sid_mrz) == 12 else (sid_front or sid_mrz)
        rec = {
            'so_dinh_danh': sid,
            'so_dinh_danh_mat_truoc': sid_front, 'so_dinh_danh_mrz': mrz.get('so', ''),
            'loai_giay': (best['loai_giay'] if best and best['loai_giay'] else ('Căn cước công dân' if len(sid) == 12 else 'Chứng minh nhân dân' if len(sid) == 9 else '')),
            'ho_ten': best['ho_ten'] if best else empty_field(note='Chỉ có mặt sau'),
            'ngay_sinh': best['ngay_sinh'] if best else empty_field(note='Chỉ có mặt sau'),
            'gioi_tinh': best['gioi_tinh'] if best else empty_field(),
            'thuong_tru': (best['thuong_tru'] if best and best['thuong_tru']['value']
                           else next((b['thuong_tru'] for b in p['backs'] if (b.get('thuong_tru') or {}).get('value')),
                                     best['thuong_tru'] if best else empty_field())),
            'han_su_dung': best['han_su_dung'] if best else empty_field(),
            'mrz': mrz,
            'so_the_doc_duoc': len(fr), 'so_mat_sau': len(p['backs']),
            'nguon': [{'file': c['file'], 'page': c['page'], 'mat': c['mat']} for c in fr + p['backs']],
            'issues': [],
        }
        if best and not isinstance(rec['ngay_sinh']['value'], date) and mrz.get('ngay_sinh'):
            rec['ngay_sinh'] = {'raw': 'MRZ', 'value': mrz['ngay_sinh'], 'src': None, 'status': 'mo'}
            rec['issues'].append('Ngày sinh lấy từ MRZ mặt sau (mặt trước không đọc được): đối chiếu ảnh')
        if not best and mrz:
            if mrz.get('ngay_sinh'):
                rec['ngay_sinh'] = {'raw': 'MRZ', 'value': mrz['ngay_sinh'], 'src': None, 'status': 'mo'}
            if mrz.get('gioi_tinh'):
                rec['gioi_tinh'] = {'raw': 'MRZ', 'value': mrz['gioi_tinh'], 'src': None, 'status': 'mo'}
            rec['issues'].append('Chỉ đọc được mặt sau: họ tên MRZ không dấu "%s", không tự đoán dấu; để trống H' % mrz.get('ten_khong_dau', ''))
        if any(b.get('ghep_mem') for b in p['backs']):
            rec['issues'].append('Mặt sau ghép theo vị trí trang/cùng file (số không khớp hoặc không đọc được): kiểm tra ảnh')
        if sid_front and mrz.get('so') and sid_front != mrz['so']:
            rec['issues'].append(f'Số mặt trước "{sid_front}" khác MRZ "{mrz["so"]}"'
                                 + (' (MRZ qua số kiểm)' if mrz.get('so_kiem_hop_le') else '') + f': chọn {sid}, đối chiếu ảnh')
        if sid and len(sid) not in (9, 12):
            rec['issues'].append(f'Số định danh đọc được {len(sid)} số (thiếu/dư số), đối chiếu ảnh')
        if len(fr) > 1:
            names = {c['ho_ten']['value'] for c in fr if c['ho_ten']['value']}
            rec['issues'].append(f'Thẻ lặp {len(fr)} lần' + (f', tên khác nhau {sorted(names)}' if len(names) > 1 else ''))
        if mrz.get('ten_khong_dau') and rec['ho_ten']['value'] and norm_name(mrz['ten_khong_dau']) != norm_name(rec['ho_ten']['value']):
            rec['issues'].append(f'Tên mặt trước "{rec["ho_ten"]["value"]}" khác MRZ "{mrz["ten_khong_dau"]}"')
        out.append(rec)
    return out, orphans


# ----------------------------------------------------------------------------
# GCN: giấy chứng nhận (tìm nhãn trên text đã bỏ dấu, lấy nguyên văn từ text gốc)
# ----------------------------------------------------------------------------
SERIAL_LABEL_PATTERN = re.compile(r'(?:so\s*)?phat\s*han[hk]\s*[:.\-\s]*([a-z]{1,2}\s?[a-z0-9]{2,3}\s?\d{3,6})')
SERIAL_RE = re.compile(r'(?<![A-ZĐ0-9])([A-ZĐ]{1,2}\s?\d{6,8})(?![0-9]|\.\d)')   # bỏ tọa độ "X 2355053.74" ở sơ đồ thửa; "Đ 700024"
REGISTER_NUMBER_PATTERN = re.compile(r'vao\s*so.{0,80}?(?<![a-z0-9])([a-z]{1,2}\s?\d{3,6}(?:/[a-z]+)?|\d{4,6})', re.DOTALL)
# Số vào sổ viết tay đè lên dòng chấm: "CN. 1001", "CN...1002", "CH..1.0.3" → chữ + số, bỏ dấu chấm/khoảng trắng xen giữa
REGISTER_BATCH_NUMBER_PATTERN = re.compile(r'vao\s*so[^\n]{0,60}?(?<![a-z0-9])([a-z]{1,2})[\s.]{0,6}(\d(?:[\s.]?\d){2,5})(?!\d)')
# "ngày/tháng/năm" OCR hay thành "ngiy", "nim"; ngày/tháng viết tay thường không đọc được → NGAY_CAP_NAM_F chỉ lấy năm để ghi chú
# dòng chấm in sẵn + chữ tay: "Ngày .. 28. . tháng . . 10. năm .. 20 03" → cho phép nhiều cụm chấm/khoảng trắng, năm có dấu cách/chấm
ISSUE_DATE_PATTERN = re.compile(r'ng[a-z]y[\s.:,]*(\d{1,2})[\s.:,]*th[a-z]{1,3}ng[\s.:,]*(\d{1,2})[\s.:,]*n[a-z]m[\s.:,]*((?:19|20)[\s.]?\d{2})(?!\d)')
# LLM ghi "[không đọc được]" cho phần viết tay mờ: "ngày 21 tháng [không đọc được] năm 2020" → ghi chú phần đọc được, không điền D
ISSUE_DATE_PART_PATTERN = re.compile(r'ng[a-z]y[\s.:,]*(\d{1,2}|\[khong doc duoc\])[\s.:,]*th[a-z]{1,3}ng[\s.:,]*(\d{1,2}|\[khong doc duoc\])'
                             r'[\s.:,]*n[a-z]m[\s.:,]*((?:19|20)\d{2}|\[khong doc duoc\])')
ISSUE_YEAR_PATTERN = re.compile(r'ng[a-z]y[\s.:,]*(\S{0,5}?)[\s.:,]*th[a-z]{1,3}ng[\s.:,]*(\S{0,5}?)[\s.:,]*n[a-z]m[\s.:,]*((?:19|20)\d{2})')
# "số" hay bị OCR đọc thành "sô", "sd", "sé", "s6"; "sử" thành "str"; "Thửa đất" thành "Thira dit"; "tờ bản đồ" thành
# "te ban do", "tờ bin dd", "td ban đồ" → nhận biến thể, chữ số vẫn phải đi sau nhãn
PARCEL_PATTERN = re.compile(r'th[ui]r?a\s*(?:d[a-z]{1,2}t?)?\s*s[a-z0-9]{1,2}\s*[:.]*\s*(\d{1,5}[a-z]?)')
SHEET_PATTERN = re.compile(r't[oed]\s*b[a-z]{1,2}n\s*d[a-z]{1,2}\s*(?:s[a-z0-9]{1,2})?\s*[:.]*\s*(\d{1,4})')   # mẫu 2009 in "Tờ bản đồ: 08" (không có chữ "số")
AREA_PATTERN = re.compile(r'dien\s*tich\s*[:.;,]*\s*(\d[\d.,]*)')      # OCR hay đọc ":" thành ";" ("Diện tích; 571,6")
# Số phát hành / số vào sổ nằm trong câu ghi chú "Cấp đổi từ GCN số AH 000008, số vào sổ H00001" hoặc
# "tách ra từ thửa 179 ... GCN số DB 500006, số vào sổ CH 00002" là của GCN CŨ, không phải của giấy này
OLD_CTX_RE = re.compile(r'cap\s*doi|tach\s*ra|tach\s*thua|gcn\s*so|gcnqsd|chung\s*nhan\s*so')


def _is_old_ctx(ft, pos, span=80):
    return bool(OLD_CTX_RE.search(ft[max(0, pos - span):pos]))
LAND_USE_PATTERN = re.compile(r'muc\s*dich\s*s[a-z]{1,3}\s*dung(?:\s*dat)?\s*[:.]*[ \t]*\n?[ \t]*([^\n]+)')   # giá trị có thể ở dòng dưới nhãn
# Mẫu GCN 2024: "c. Loại đất: Đất ở tại đô thị 300,0m²; Đất trồng cây lâu năm 256,1m²" (nhiều loại, mỗi loại một diện tích)
LAND_TYPE_PATTERN = re.compile(r'(?<![a-z])loai\s*dat\s*[:.]*\s*([^\n]+)')
LAND_TYPE_PART_RE = re.compile(r'(.+?)\s*(\d+[.,]\d+)')          # diện tích luôn có phần thập phân ("493,0", "78,6")
# Tên loại đất bị OCR méo ("Đất ư›.ồng cây lâU nănm", "Đắt ở tại đồ1hj"): nhận theo cụm đặc trưng
LAND_TYPE_LOOSE = [(r'cay\s*lau\s*n', 'CLN'), (r'\bo\s*tai\s*do', 'ODT'), (r'tai\s*nong\s*th', 'ONT'), (r'thuy\s*san', 'NTS'),
                  (r'hang\s*nam\s*khac', 'HNK'), (r'chuyen\s*trong\s*lua', 'LUC'), (r'lua\s*con\s*lai', 'LUK')]


def _land_code(name):
    low = fold(name)
    code = next((c for k, c in LAND_USE_TO_CODE.items() if k in low), '')
    if not code:
        code = next((c for k, c in LAND_TYPE_LOOSE if re.search(k, low)), '')
    return code
TERM_PATTERN = re.compile(r'thoi\s*han\s*s[a-z]{1,3}\s*dung\s*[:.]*\s*([^\n]+)')
ORIGIN_PATTERN = re.compile(r'nguon\s*goc\s*su\s*dung\s*[:.]*\s*([^\n]+)')
# Địa chỉ THỬA ĐẤT: không lấy "Địa chỉ thường trú" của chủ (chuẩn hóa 2 cấp cần địa chỉ thửa) và không dính "Sổ địa chính: Trang…"
ADDRESS_PATTERN = re.compile(r'dia\s*chi(?!nh)\s*(?!thuong\s*tru)(?:thua\s*dat)?\s*[:.]+\s*([^\n]+)')
# Chữ viết hoa đứng ngay sau tên trên cùng dòng mà không thuộc tên (14/11/2026 — bìa đỏ cũ chép liền "Hộ ông Nguyễn Văn Sinh Sinh năm:
# 1962", "Bà: Nguyễn Thị Khuyên Năm sinh: 1963", "… Thường trú …", "Bà: Hoàng Thị Năm Mất": trước đó H thành "Nguyễn Văn Sinh Sinh",
# thẻ GT cùng người báo không khớp). Tên thật "Sinh", "Năm", "Thường" vẫn nhận: chỉ dừng khi theo sau là phần của nhãn
NOT_A_NAME = (r'(?!Sinh[ \t]*(?:n[ăa][mn]|ngày|[:.\d|])|Năm[ \t]+sinh|Thường[ \t]+trú|Mất(?![A-Za-zĐđÀ-ỹ])'
                  r'|Số(?![A-Za-zĐđÀ-ỹ])|CMND|CMTND|CCCD)')
OWNER_RE = re.compile(r'(?<![A-Za-zĐđÀ-ỹ])([Hh][ộo]\s+[ôoÔO]ng|[Hh][ộo]\s+[bB][àa]|[ÔOôo]ng|[Bb][àa])\s*[:.]?[ \t]*\|?[ \t]*'
                      r'([A-ZĐÀ-Ỹ][A-Za-zĐđÀ-ỹ]+(?:[ \t]+' + NOT_A_NAME + r'(?:[A-ZĐÀ-Ỹ][A-Za-zĐđÀ-ỹ]+|[vV]ăn|[tT]hị)){1,5})')
# tên không vắt sang dòng sau ("Sinh năm"); đệm "văn"/"thị" viết thường ("Nguyễn văn Mẫu") vẫn nhận; mẫu 2006 LLM chép dạng bảng
# "Hộ ông: | Ngô Văn Thử | Sinh năm: 1962" → cho phép một dấu "|" giữa danh xưng và tên (05/11/2026)
# Dòng chủ ghi "Hộ gia đình: Ông A ..." (cachnhap 05/11/2026: M = Hộ gia đình) — chỉ tính khi ngay sau là Ông/Bà, không tính "hộ gia
# đình" trong ghi chú / nguồn gốc / biến động ("phân chia QSD đất chung của hộ gia đình cho ông …")
HOUSEHOLD_PATTERN = re.compile(r'(?<![a-z])ho\s*gia\s*dinh\s*[:.,]?[ \t]*\|?[ \t]*(?:gom\s*[:.]?\s*)?(?:ong|ba)\b')
HOUSEHOLD_TYPE_PATTERN = re.compile(r'(?:chung\s*cua|phan\s*chia|tai\s*san|cho)\s*$')
# Địa chỉ thường trú của chủ trên GCN (cột L, giữ nguyên như GCN): "Địa chỉ thường trú: Thôn Triệu - Đan Hội - Huyện Lục Nam - …"
PERMANENT_RESIDENCE_PATTERN = re.compile(r'(?:dia\s*chi\s*)?(?:thuong\s*tru|noi\s*thuong\s*tru)(?:\s*tai)?\s*[:.]+[ \t]*\|?[ \t]*([^\n|;]+)')
# Địa chỉ người nhận trong dòng biến động: "…, Địa chỉ thường trú: thôn Triệu, xã Đan Hội, …; tại mã hồ sơ …" / "Địa chỉ tại thôn …";
# hết ở "theo hợp đồng …" / "do nhận chuyển nhượng …" / "và vợ: Bà …" (người nhận kế tiếp có địa chỉ riêng) — 10/11/2026: địa chỉ này
# ghi nguyên văn vào L, không còn đổi 2 cấp như cột Q
RECIPIENT_ADDRESS_PATTERN = re.compile(r'(?:dia\s*chi(?:\s*thuong\s*tru)?|thuong\s*tru)(?:\s*tai)?\s*[:.]?\s*'
                            r'((?:thon|xom|tdp|to\s*dan\s*pho|khu|so\s*nha|ap|lang)\b[^;|\n]*?)'
                            r'(?=\s*(?:[;|]|$|\.(?:\s|$)|,?\s*(?:tai|theo)\s*(?:(?:ma\s*)?ho\s*so|hop\s*dong)|do\s*nhan(?![a-z])'
                            r'|va\s+(?:vo|chong|ong|ba)(?![a-z])))')
# Đính chính HỌ TÊN ở trang Những thay đổi (cột H lấy tên đã đính chính): "Nội dung tên đệm của chủ sử dụng đất … là: ông Trịnh Văn Giả
# có sai sót. Nay đính chính lại là: ông Trịnh Xuân Giả", "Đính chính nội dung họ tên của bà … từ bà A thành bà B"
NAME_CORRECTION_KW_PATTERN = re.compile(r'ten\s*ho|ho\s*(?:va\s*)?ten|ten\s*dem|ten\s*goi|noi\s*dung\s*ten')
NAME_CORRECTION_SEP_PATTERN = re.compile(r'(?:dinh\s*chinh(?:\s*lai)?\s*(?:la|thanh)|(?<![a-z])thanh(?![a-z]))\s*[:.]?\s*')
NAME_AFTER_PATTERN = re.compile(r'(?:(?:[Hh][ộo]\s+)?(?:[ÔOôo]ng|[Bb][àa])\s*[:.]?\s*)?'
                       r'([A-ZĐÀ-Ỹ][A-Za-zĐđÀ-ỹ]+(?:[ \t]+(?:[A-ZĐÀ-Ỹ][A-Za-zĐđÀ-ỹ]+|[vV]ăn|[tT]hị)){1,5})')
# GCN mẫu mới ghi "Mảnh trích đo (số) 09-2016" thay cho tờ bản đồ: không phải số tờ → T trống, U vẫn là số thửa (cachnhap 05/11/2026)
MAP_EXCERPT_PATTERN = re.compile(r'manh\s*trich\s*do')
# Mẫu 2003 (UBND huyện cấp): "Hộ ông (bà) : Tống Văn Tra+Vũ Thị Nháp" — nhiều tên nối bằng "+", "và" hoặc ","
# "Hộ ông (bà): A", "Hộ ông(bà): A", "Hộ ông/bà: A", "Hộ ông bà: A" (dạng cuối phải có dấu : — không nhầm tên)
MR_MRS_HOUSEHOLD_PATTERN = re.compile(r'ho\s*ong\s*(?:\(\s*ba\s*\)|/\s*ba(?![a-z])|\s+ba\s*(?=:))\s*[:.]?\s*([^\n]+)')
# Phần sau tên trên dòng "Hộ ông (bà): Dương Văn Bình Sinh năm: 1954" / "… Giáp Xuân Trình | Sinh năm: 1947" / "… Nguyễn Văn [không đọc
# được]" (14/11/2026: trước đó cả phần này vào tên). "Dương Văn Sinh Năm sinh: 1960" hết ở "Năm sinh" (nhãn phải có số / dấu : theo sau);
# "Giáp Văn Nam Sinh năm: 1960", "Phạm Thị Năm Sinh năm: 1962" hết ở "Sinh năm" — chữ "Nam" / "Năm" cuối tên + "Sinh" không phải nhãn
# "Năm sinh" (nhãn ấy không đứng trước chữ "năm")
AFTER_NAME_PATTERN = re.compile(r'\||\[|sinh\s*n[a][mn]\s*[:.]|sinh\s*ngay|nam\s*sinh(?!\s*n[a][mn])|(?<![a-z])sn\s*[:.\d]'
                       r'|(?<![a-z])so\s*(?:cm|cc|dinh|giay)'
                       r'|cmnd|cmtnd|cccd|thuong\s*tru|dia\s*chi')
# Mẫu 2003: bảng "Số tờ bản đồ | Số thửa | Diện tích (m²) | Mục đích sử dụng | Thời hạn sử dụng | Phần ghi thêm",
# mỗi dòng một loại sử dụng (LLM có thể chép dạng "9 | 108 | 300 | T | Lâu dài" hoặc "5 42 57,7 T Lâu dài")
TABLE_2003_HEAD_PATTERN = re.compile(r'so\s*to\s*ban\s*do\s*\|?\s*so\s*thua\s*\|?\s*dien\s*tich[^\n]*')
TABLE_2003_ROW_RE = re.compile(r'^\s*\|?\s*(\d{1,4})\s*\|?\s+(\d{1,5})\s*\|?\s+(\d+(?:[.,]\d+)?)\s*\|?\s*([^|\n]*?)\s*(?:\|.*)?$')
TABLE_2003_TERM_RE = re.compile(r'\s*\|?\s*(?:lau\s*dai|den\s+|\d{1,2}/\d{4})')
# Bảng 2003 để trống / gạch cột tờ–thửa, cán bộ viết tay số tờ / thửa ở cột "Phần ghi thêm" (21/11/2026, phiên Tam Kiều):
# "Tờ 114 TH 59", "Tờ 57 - Thửa 94", "tờ 57 / thửa 74", "Tờ số 64 Thửa 130", "Tờ 66 TH14" (text đã fold)
EXTRA_SHEET_PARCEL_NOTE_PATTERN = re.compile(r'\bto\s*(?:ban\s*do\s*)?(?:so\s*)?[.:]?\s*(\d{1,3})\s*[-–—/,;.]?\s*'
                                r'(?:thua|th)\s*(?:dat\s*)?(?:so\s*)?[.:]?\s*(\d{1,5})\b')
OLD_SYMBOL = {'t': 'đất ở (thổ cư)', 'vuon': 'đất vườn (cây lâu năm)', 'lnk': 'cây lâu năm khác', 'lua': 'đất lúa', 'drm': 'đất trồng lúa còn lại (ĐRM)',
              'ao': 'ao (nuôi trồng thủy sản)', 'mau': 'đất màu (cây hàng năm)', 'rts': 'rừng trồng sản xuất'}
# Ký hiệu cũ → mã hiện hành (người dùng chốt 02/11/2026 "tự quy đổi sang mã mới"; Lúa không rõ LUC/LUK → LUC). Ô Z/AE quy đổi
# được tô vàng + ghi chú để người kiểm xem lại; ký hiệu ngoài bảng để trống mã
OLD_SYMBOL_CODE = {'t': 'ONT', 'vuon': 'CLN', 'lnk': 'CLN', 'rts': 'RSX', 'lua': 'LUC', 'mau': 'HNK', 'ao': 'NTS', 'drm': 'LUK'}  # ĐRM → LUK (skill OCR Việt Yên, 16/12/2026); T → ONT, riêng TDP Dục Quang → ODT ở validate


@loi_rust.choose('khoa_ky_hieu_cu')
def old_symbol_key(raw):
    """'RT.S' → 'rts', 'Vườn' → 'vuon': khóa tra KY_HIEU_CU / KY_HIEU_CU_MA."""
    return re.sub(r'[^a-z]', '', fold(raw or ''))
# Mẫu 2003: "Số ....00006....QSDĐ/....2136/2003/QĐ-UB/H" — số vào sổ viết tay, toàn số, đi kèm "QSDĐ"
TOTAL_AREA_2003_PATTERN = re.compile(r'duoc\s*quyen\s*su\s*dung\s*\(?[\s.]*(\d[\d.,]*)')   # "Được quyền sử dụng ( 407,4 ) m² đất"
REGISTER_NUMBER_2003_PATTERN = re.compile(r'vao\s*so\s*cap\s*giay.{0,80}?so[\s.]{0,12}(\d{4,6})[\s.]{0,12}/?\s*qsd', re.DOTALL)
# Mẫu 2009 nhiều mục đích: "Đất ở đô thị (ODT): 100 m². Đất trồng cây lâu năm (CLN): 281 m²." → từng mã kèm diện tích
LAND_USE_CODE_AREA_RE = re.compile(r'\((odt|ont|cln|luc|luk|bhk|hnk|nts|rsx|lnq|skc|chn|nkh)\)\s*[:.]*\s*(\d+(?:[.,]\d+)?)\s*m')
# Mẫu 2009 nhiều thửa (UBND huyện cấp sau dồn điền đổi thửa): bảng "Tờ bản đồ số | Thửa đất số | Diện tích (m²) | Hình thức sử dụng |
# Mục đích sử dụng | Thời hạn sử dụng | Nguồn gốc sử dụng", mỗi dòng một thửa; "Tổng diện tích: 3,863.8 m²" là tổng các thửa
TABLE_2009_HEAD_PATTERN = re.compile(r'^[ \t|]*to\s*ban\s*do(?:\s*so)?\s*\|\s*(?:so\s*)?thua(?:\s*dat)?(?:\s*so)?\s*\|[^\n]*dien\s*tich[^\n]*$', re.M)
TABLE_2009_COLUMNS = (('to', r'to\s*ban\s*do'), ('thua', r'thua'), ('dt', r'dien\s*tich'), ('md', r'muc\s*dich'),
                 ('th', r'thoi\s*han'), ('ng', r'nguon\s*goc'))
TOTAL_AREA_PATTERN = re.compile(r'tong\s*dien\s*tich\s*[:.]*\s*(\d[\d.,]*)')
RESIDENTIAL_NUMBER_RE = re.compile(r'\d{1,5}[a-z]?')            # ô tờ / thửa
RESIDENTIAL_AREA_RE = re.compile(r'\d[\d.,]*')                # ô diện tích
# "Sinh năm: 1962" / mẫu 2006 "Năm sinh: 1964" / dòng biến động bìa đỏ cũ "ông … (SN 1972)" (10/11/2026)
BIRTH_YEAR_PATTERN = re.compile(r'(?:sinh\s*n[aă]m|n[aă]m\s*sinh|(?<![a-z])sn(?![a-z]))\s*[:.]*\s*\|?\s*(\d{4})')
GCN_BIRTH_DATE_PATTERN = re.compile(r'(?:sinh\s*ngay|ngay\s*sinh)\s*[:.]*\s*(\d{1,2}\s*[/.\-]\s*\d{1,2}\s*[/.\-]\s*\d{4})')
# 12 chữ số thử trước, nếu không regex cắt CCCD 12 số còn 9 số
# "120 000 019" in cách quãng; CCCD 12 số in cách quãng "0240 8900 0023" / "024 062 000 024" (10/11/2026 — trước đó dạng 3-3-3-3 bị cắt
# còn 9 số đầu, dạng 4-4-4 không đọc được)
GCN_ID_PATTERN = re.compile(r'(?:cmnd|cmtnd|cccd|can\s*cuoc|chung\s*minh|dinh\s*danh)[^\d\n]{0,25}'
                      r'(\d{12}|\d{4}\s\d{4}\s\d{4}|\d{3}\s\d{3}\s\d{3}\s\d{3}|\d{9}|\d{3}\s\d{3}\s\d{3})')
CORRECTION_PATTERN = re.compile(r'(?:so\s*giay\s*to|cccd|can\s*cuoc|cmnd)\s*cua\s*(?:ong|ba)\s+([^,\n]{3,40}?)\s*(?:,|co\s*sai)'
                          r'.{0,80}?dinh\s*chinh.{0,60}?(\d{12}|\d{9})', re.DOTALL)
AMEND_HEAD_F = re.compile(r'nhung\s*thay\s*do[iu]\s*sau\s*khi\s*cap')
# Phần Những thay đổi hết ở dòng cuối trang IV "Người được cấp Giấy chứng nhận không được sửa chữa, tẩy xóa…" hoặc ở quốc hiệu của trang
# kế: GCN mẫu 2009 quét trang đôi (bìa sau IV + bìa trước I) LLM chép thành một trang "IV … CỘNG HÒA … I. Tên người sử dụng đất: Bà …" —
# chủ ở bìa trước không phải người trong biến động (05/11/2026; trước đó 87/368 hồ sơ An Đức mất tên chủ trên GCN)
AMEND_FOOTER_F = re.compile(r'nguoi\s*duoc\s*cap\s*giay\s*chung\s*nhan\s*khong\s*duoc\s*sua\s*chua[^\n]*')
# GCN bìa đỏ cũ in sẵn dưới bảng Những thay đổi: "NGƯỜI ĐƯỢC CẤP GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT CẦN CHÚ Ý: … khi chuyển đổi, chuyển
# nhượng, cho thuê, thừa kế, tặng cho…" — không phải biến động (10/11/2026: trước đó dòng đổi CMND → CCCD kèm đoạn này bị coi là chuyển quyền)
AMENDMENT_NOTE_PATTERN = re.compile(r'nguoi\s*duoc\s*cap\s*giay\s*chung\s*nhan[^\n]{0,40}?can\s*chu\s*y')
NATIONAL_EMBLEM_PATTERN = re.compile(r'cong\s*hoa\s*xa\s*hoi\s*chu\s*nghia')


def change_region(ft):
    """(đầu, cuối) của phần Những thay đổi trên text đã fold (từ tiêu đề tới hết dòng "Người được cấp … không được sửa chữa…", tới đoạn
    in sẵn "Người được cấp giấy chứng nhận … cần chú ý" hoặc tới quốc hiệu kế tiếp), hoặc None khi trang không có phần đó."""
    m = AMEND_HEAD_F.search(ft)
    if not m:
        return None
    end = [len(ft)]
    if (x := AMEND_FOOTER_F.search(ft, m.end())):
        end.append(x.end())
    if (x := AMENDMENT_NOTE_PATTERN.search(ft, m.end())):
        end.append(x.start())
    if (x := NATIONAL_EMBLEM_PATTERN.search(ft, m.end())):
        end.append(x.start())
    return m.start(), min(end)


def _inside_change_region(region, pos):
    """Vị trí pos nằm trong phần Những thay đổi (vung_bien_dong)."""
    return region is not None and region[0] < pos < region[1]
# Câu chuyển quyền trong phần biến động (khi LLM bỏ dòng ngày, vẫn tách được từng sự kiện theo thứ tự in)
TRANSFER_KW_RE = re.compile(r'tang\s*cho|(?:de\s*)?thua\s*ke(?:\s*quyen\s*su\s*dung\s*dat)?\s*cho|chuyen\s*nhuong\s*cho|nhan\s*chuyen\s*nhuong'
                            r'|thanh\s*tai\s*san\s*rieng\s*cua|phan\s*chia[^|\n]{0,60}?(?<![a-z])cho(?![a-z])')
AMEND_DATE_RE = re.compile(r'(?<!\d)(\d{1,2}\s?/\s?\d{1,2}\s?/\s?\d{4})(?!\d)')
LAND_CODE_RE = re.compile(r'\b(ONT|ODT|CLN|LUC|LUK|BHK|NTS|HNK|RSX|CHN|LUA|NKH|DGT|SKC|LNQ)\b')
LAND_USE_TO_CODE = {'dat o tai nong thon': 'ONT', 'dat o tai do thi': 'ODT', 'dat trong cay lau nam': 'CLN',
                'dat chuyen trong lua': 'LUC', 'dat trong lua con lai': 'LUK', 'dat nuoi trong thuy san': 'NTS',
                'dat bang trong cay hang nam khac': 'BHK', 'dat trong cay hang nam khac': 'HNK'}


def _table_2003(t, ft):
    """Bảng mẫu 2003 → [(số tờ, số thửa, diện tích raw, mục đích raw, spans)]; spans = {'to','thua','dt','md'} trên text gốc.
    Nhận kiểu ngang ("9 | 108 | 300 | T | Lâu dài" hoặc "5 42 57,7 T Lâu dài") lẫn kiểu dọc (LLM chép mỗi ô một dòng:
    tiêu đề 5–6 dòng rồi "9\\n108\\n300\\nT\\nLâu dài")."""
    hm = TABLE_2003_HEAD_PATTERN.search(ft)
    if not hm:
        return []
    lines, pos = [], 0
    for line in ft.split('\n'):
        lines.append((pos, line))
        pos += len(line) + 1
    after = [(p, l) for p, l in lines if p >= hm.end()]
    out = []

    def strip_span(p, l):
        return (p + len(l) - len(l.lstrip()), p + len(l.rstrip()))

    if '\n' not in ft[hm.start():hm.end()]:                       # kiểu ngang
        for p, l in after[:8]:
            rm = TABLE_2003_ROW_RE.match(l)
            if rm:
                md_fold = TABLE_2003_TERM_RE.split(rm.group(4))[0]
                md_span = (p + rm.start(4), p + rm.start(4) + len(md_fold))
                out.append((rm.group(1), rm.group(2), rm.group(3), t[md_span[0]:md_span[1]].strip(' |'),
                            {'to': (p + rm.start(1), p + rm.end(1)), 'thua': (p + rm.start(2), p + rm.end(2)),
                             'dt': (p + rm.start(3), p + rm.end(3)), 'md': md_span}))
                continue
            row = _table_2003_row_cell(t, p, l)
            if row:
                out.append(row)
            elif l.strip(' |') and l.count('|') < 3:
                break                                                # hết bảng (dòng ngày ký, chữ ký...); dòng bảng thiếu ô → bỏ qua
        return out
    i = 0                                                            # kiểu dọc: bỏ nốt các dòng tiêu đề còn lại
    while i < min(len(after), 4) and not re.fullmatch(r'\s*\d{1,4}\s*', after[i][1]):
        i += 1
    while i + 3 < len(after):
        (pa, a), (pb, b), (pc, c), (pd, d) = after[i:i + 4]
        if not (re.fullmatch(r'\s*\d{1,4}\s*', a) and re.fullmatch(r'\s*\d{1,5}\s*', b)
                and re.fullmatch(r'\s*\d+(?:[.,]\d+)?\s*', c) and d.strip() and not re.match(r'\s*\d', d)):
            break
        sd = strip_span(pd, d)
        out.append((a.strip(), b.strip(), c.strip(), t[sd[0]:sd[1]].strip(' |'),
                    {'to': strip_span(pa, a), 'thua': strip_span(pb, b), 'dt': strip_span(pc, c), 'md': sd}))
        i += 4
        if i < len(after) and TABLE_2003_TERM_RE.match(after[i][1]):
            i += 1                                                   # ô "Thời hạn sử dụng"
    return out


def _table_cell(p, l, skip_first_cell=False):
    """Các ô của một dòng bảng chép dạng "a | b | c" → [(start, end)] trên text gốc (đã bỏ khoảng trắng hai đầu ô).
    Dòng bắt đầu bằng "|" ở bảng 2003 nghĩa là ô đầu trống (" | | 918 | Vườn"), nên chỉ bỏ ô trước dấu | đầu dòng khi tiêu đề bảng
    cũng mở bằng "|" (bảng kiểu markdown: bo_o_dau)."""
    out, s = [], 0
    for cell in l.split('|'):
        lead = len(cell) - len(cell.lstrip())
        out.append((p + s + lead, p + s + max(lead, len(cell.rstrip()))))
        s += len(cell) + 1
    if skip_first_cell and l.lstrip().startswith('|'):
        out = out[1:]
    return out


def _table_2003_row_cell(t, p, l):
    """Dòng bảng mẫu 2003 không có số tờ/thửa: "– | – | 400 | T | lâu dài |", "Thôn Triệu | | 400 | T | Lâu Dài |",
    " | | 536 | Vườn | Lâu Dài |", "Triệu | [không đọc được] | N | RT.S |" (bảng ghi tên thôn, gạch, hoặc để trống ở cột tờ/thửa).
    Ô tờ/thửa không phải số → rỗng; ô diện tích không phải số → giữ raw (dien_tich trống). Không đủ 4 ô hoặc mục đích trống → None.
    Lấy thêm (21/11/2026): ô tờ "Kiệu Đồng 68" + ô thửa "- 32" → tờ 68 / thửa 32; cả hai ô không có số mà cột Phần ghi thêm có chữ
    viết tay "Tờ 114 TH 59" (GHI_THEM_TO_THUA_F, tìm từ ô diện tích trở đi) → tờ 114 / thửa 59. Khi đó spans['ghi'] = nguyên văn chữ
    đã dùng (parse_gcn_pages ghi chú để người kiểm đối chiếu ảnh)."""
    if l.count('|') < 3:
        return None
    cells = _table_cell(p, l)
    if len(cells) < 4:
        return None
    (a, b, c, d) = cells[:4]
    md = t[d[0]:d[1]].strip()
    area = t[c[0]:c[1]].strip()
    if not md or not area or re.match(r'\d', md) or TABLE_2003_TERM_RE.match(fold(md)):
        return None

    def number(span, pattern=r'\d{1,5}'):
        m = re.fullmatch(pattern, fold(t[span[0]:span[1]]).strip())
        if not m:
            return '', (span[0], span[0])
        lead = len(t[span[0]:span[1]]) - len(t[span[0]:span[1]].lstrip())
        s, e = span[0] + lead + m.start(m.lastindex or 0), span[0] + lead + m.end(m.lastindex or 0)
        return t[s:e], (s, e)
    (sheet_number, sheet_span), (parcel_number, parcel_span) = number(a), number(b, r'[-–—]?\s*(\d{1,5})')
    write = ''
    if not sheet_number and parcel_number:                       # "Kiệu Đông 68 | - 32": tên thôn (Kiệu Đông, Tam Kiệu) rồi số tờ (21/11/2026)
        sheet_number, sheet_span = number(a, r'[a-z][a-z .]*?\s(\d{1,4})')
        write = t[a[0]:a[1]].strip() if sheet_number else ''
    if not sheet_number and not parcel_number:                   # số viết tay ở cột Phần ghi thêm: "Tờ 114 TH 59", "Tờ 57 - Thửa 94"
        gm = EXTRA_SHEET_PARCEL_NOTE_PATTERN.search(fold(l), c[0] - p)
        if gm:
            sheet_number, sheet_span = gm.group(1), (p + gm.start(1), p + gm.end(1))
            parcel_number, parcel_span = gm.group(2), (p + gm.start(2), p + gm.end(2))
            add = re.match(r'(?:\s*\+\s*\d{1,5})*', fold(l)[gm.end():]).group(0)      # "TH 336+369": ghi đủ để người kiểm thấy
            write = t[p + gm.start():p + gm.end() + len(add)].strip()
    return (sheet_number, parcel_number, area, md, {'to': sheet_span, 'thua': parcel_span, 'dt': c, 'md': d, 'o_to': t[a[0]:a[1]].strip(), 'ghi': write})


def _table_2009(t, ft):
    """Bảng thửa mẫu 2009 nhiều thửa "Tờ bản đồ số | Thửa đất số | Diện tích (m²) | Hình thức sử dụng | Mục đích sử dụng |
    Thời hạn sử dụng | Nguồn gốc sử dụng" → ([{cột: (start, end)}] mỗi dòng một thửa, span dòng tiêu đề). Cột nhận theo tên ở tiêu đề;
    dòng phải có tờ, thửa là số và diện tích là số; dừng ở dòng đầu tiên không khớp mà có chữ ("2. Nhà ở: -/-")."""
    hm = TABLE_2009_HEAD_PATTERN.search(ft)
    if not hm:
        return [], None
    head = ft[hm.start():hm.end()]
    md_kieu = head.lstrip().startswith('|')
    column = {}
    for i, cell in enumerate(head.strip().strip('|').split('|')):
        k = next((k for k, rx in TABLE_2009_COLUMNS if re.search(rx, cell) and k not in column), None)
        if k:
            column[k] = i
    out, pos = [], hm.end() + 1
    for l in t[pos:].split('\n'):
        p, pos = pos, pos + len(l) + 1
        if not l.strip(' |') or re.fullmatch(r'[\s|:\-]+', l):
            continue                                     # dòng trống / dòng kẻ "|---|---|" của bảng markdown
        cells = _table_cell(p, l, md_kieu)
        get = {k: cells[i] for k, i in column.items() if i < len(cells)}
        if 'to' in get:                                  # chữ lạc đầu dòng ("Thiếu 70 | 7 | ...") → chỉ lấy số ở cuối ô tờ
            s, e = get['to']
            m = re.fullmatch(r'[^\d|]*?\s(\d{1,5})', t[s:e])
            if m:
                get['to'] = (s + m.start(1), e)
        val = {k: t[s:e] for k, (s, e) in get.items()}
        if not (re.fullmatch(r'\d{1,5}', val.get('to', '')) and RESIDENTIAL_NUMBER_RE.fullmatch(fold(val.get('thua', '')))
                and RESIDENTIAL_AREA_RE.fullmatch(val.get('dt', ''))):
            break
        out.append(get)
    return out, (hm.start(), hm.end())


def _household_pos(ftx, region):
    """Vị trí nhãn "Hộ gia đình: Ông/Bà …" ở phần cấp (trước Những thay đổi); bỏ "… chung của hộ gia đình cho ông …"."""
    return [m.start() for m in HOUSEHOLD_PATTERN.finditer(ftx)
            if not _inside_change_region(region, m.start()) and not HOUSEHOLD_TYPE_PATTERN.search(ftx[max(0, m.start() - 25):m.start()])]


LAND_PARCEL_HEAD_PATTERN = re.compile(r'thua\s*dat')


def _owners_from(prx, ftx, region):
    """Người sử dụng đất trên một bản text (chính hoặc phụ): tiền tố Ông/Bà/Hộ + tên, kèm năm sinh (ngày sinh đủ nếu GCN in), số giấy tờ,
    địa chỉ thường trú (chủ ở trang cấp: dòng "Địa chỉ thường trú" đứng sau gần nhất, trước phần thửa đất — mẫu 2006/2019 ghi một dòng
    chung sau các chủ) và cờ ho_gia_dinh (đứng sau nhãn "Hộ gia đình: Ông/Bà …")."""
    out = []
    household_positions = _household_pos(ftx, region)
    for m in OWNER_RE.finditer(prx.text):
        f = field_span(prx, m.start(2), m.end(2), re.sub(r'\s+', ' ', m.group(2).strip()))
        f['tien_to'] = m.group(1)
        nxt = OWNER_RE.search(prx.text, m.end())      # năm sinh/số giấy tờ chỉ lấy tới người kế tiếp, không lấn sang
        after = ftx[m.end():min(m.end() + 200, nxt.start() if nxt else len(ftx))]
        sn = BIRTH_YEAR_PATTERN.search(after)
        f['sinh_nam'] = sn.group(1) if sn else ''
        ns = GCN_BIRTH_DATE_PATTERN.search(after)
        f['ngay_sinh'] = parse_date(ns.group(1)) if ns else None
        if f['ngay_sinh'] and not f['sinh_nam']:
            f['sinh_nam'] = str(f['ngay_sinh'].year)
        idm = GCN_ID_PATTERN.search(after)
        f['so_giay_to'] = re.sub(r'\s', '', idm.group(1)) if idm else ''
        f['la_ho'] = m.group(1).lower().startswith('h')
        f['trong_bien_dong'] = _inside_change_region(region, m.start())
        f['ho_gia_dinh'] = not f['trong_bien_dong'] and any(p <= m.start() for p in household_positions)
        f['dia_chi'] = ''
        if not f['trong_bien_dong']:
            stop = LAND_PARCEL_HEAD_PATTERN.search(ftx, m.end())
            end = min(stop.start() if stop else len(ftx), region[0] if region and region[0] > m.end() else len(ftx), m.end() + 700)
            tm = PERMANENT_RESIDENCE_PATTERN.search(ftx, m.end(), max(end, m.end()))
            if tm:
                f['dia_chi'] = re.sub(r'\s+', ' ', prx.text[tm.start(1):tm.end(1)]).strip(' .,')
        out.append(f)
    return out


# Mẫu 2003 (UBND huyện) không có dòng "Địa chỉ thửa đất": thôn in rời một dòng ("Thôn Trung") rồi "Tại: Thị Trấn Bích Động",
# "Huyện Việt Yên", "Tỉnh Bắc Giang" mỗi dòng một cấp → ghép thành địa chỉ, đánh dấu suy_ra để người kiểm xem lại (chốt 23/10/2026)
AT_PATTERN = re.compile(r'^[ \t]*tai\s*[:.]\s*([^\n]+?)[ \t]*$', re.M)
STANDALONE_VILLAGE_PATTERN = re.compile(r'^[ \t]*((?:thon|tdp|to dan pho|xom|khu|lang)\s+[^\n|:,]{1,40}?)[ \t]*$', re.M)
UPPER_LEVEL_PATTERN = re.compile(r'^[ \t]*((?:huyen|thi xa|tx|thanh pho|tp|tinh)\b[^\n]*?)[ \t]*$', re.M)


def _address_2003(pr, ft):
    """→ trường địa chỉ suy ra từ dòng thôn in rời + "Tại: <thị trấn/xã>" + các dòng huyện/tỉnh kế tiếp; None nếu thiếu một trong hai."""
    at_match, village_match = AT_PATTERN.search(ft), STANDALONE_VILLAGE_PATTERN.search(ft)
    if not at_match or not village_match:
        return None
    parts = [pr.text[village_match.start(1):village_match.end(1)].strip(), pr.text[at_match.start(1):at_match.end(1)].strip()]
    pos = at_match.end()
    while True:                                   # "Huyện Việt Yên" / "Tỉnh Bắc Giang" ngay sau dòng "Tại:"
        m = UPPER_LEVEL_PATTERN.match(ft, pos + 1) if pos < len(ft) and ft[pos] == '\n' else None
        if not m:
            break
        parts.append(pr.text[m.start(1):m.end(1)].strip())
        pos = m.end()
    f = field_span(pr, village_match.start(1), village_match.end(1), ', '.join(parts))
    f['suy_ra'] = True
    return f


def _all_patterns(pr, ft, regex, group=1, conv=None, skip=()):
    """Mọi lần khớp regex → field; bo: các khoảng (tiêu đề bảng) mà nhãn nằm trong thì bỏ."""
    out = []
    for m in regex.finditer(ft):
        if any(s <= m.start() < e for s, e in skip):
            continue
        raw = pr.text[m.start(group):m.end(group)]
        out.append(field_span(pr, m.start(group), m.end(group), conv(raw) if conv else None))
    return out


@loi_rust.choose('chuan_serial')
def _normalize_serial(raw):
    """Số phát hành về dạng "CV 300012": chữ hoa + một dấu cách + số (LLM có lúc chép "Y900013", "cv 300012"); chữ Đ giữ ("Đ 700024")."""
    v = re.sub(r'\s+', ' ', (raw or '').strip().upper())
    return re.sub(r'^([A-ZĐ]{1,2})\s*(\d+)$', r'\1 \2', v)


@loi_rust.choose('digits_close')
def _digits_close(a, b):
    polygon, db = re.sub(r'\D', '', a or ''), re.sub(r'\D', '', b or '')
    if not polygon or not db:
        return False
    if polygon == db:
        return True
    return len(polygon) == len(db) and sum(x != y for x, y in zip(polygon, db)) <= 1


def _name_after_last_transfer(content):
    """Một mốc ngày có thể gom nhiều câu chuyển quyền (LLM bỏ dòng ngày giữa chừng): người nhận HIỆN TẠI là các tên đứng sau
    từ khóa chuyển quyền cuối cùng trong đoạn; không có từ khóa → []."""
    marks = list(TRANSFER_KW_RE.finditer(fold(content)))
    if not marks:
        return []
    return [re.sub(r'\s+', ' ', m.group(2)) for m in OWNER_RE.finditer(content[marks[-1].start():])]


def _name_correction(pr, base, end=None):
    """Đính chính họ tên trong phần Những thay đổi (text từ vị trí base) → [{'cu', 'moi', 'src'}]: sau nhãn tên ("họ tên", "tên đệm",
    "tên họ"…) có "đính chính (lại) là/thành" hoặc "thành" rồi một tên viết hoa (có thể kèm Ông/Bà) — tên mới; tên cũ là người Ông/Bà
    nhắc cuối cùng trước đó (có thể trống: "đính chính lại là Lê Thị Minh Mượn"). Đính chính năm sinh / số giấy tờ không có nhãn tên
    nên không vào đây."""
    t = pr.text
    ft = fold(t)
    out = []
    last = len(ft) if end is None else end
    for kw in NAME_CORRECTION_KW_PATTERN.finditer(ft, base, last):
        end = min(last, kw.end() + 260)
        if 'dinh chinh' not in re.sub(r'\s+', ' ', ft[max(base, kw.start() - 120):end]):
            continue
        for sep in NAME_CORRECTION_SEP_PATTERN.finditer(ft, kw.end(), end):
            after = NAME_AFTER_PATTERN.match(t, sep.end())
            if not after:
                continue
            new = re.sub(r'\s+', ' ', after.group(1)).strip()
            before = [re.sub(r'\s+', ' ', x.group(2)).strip() for x in OWNER_RE.finditer(t[kw.start():sep.start()])]
            old = before[-1] if before else ''
            if ' '.join(unicodedata.normalize('NFC', old).casefold().split()) == ' '.join(unicodedata.normalize('NFC', new).casefold().split()):
                continue                  # so có dấu: "Thủy" → "Thúy" là đính chính
            if not any(norm_name(new) == norm_name(x['moi']) for x in out):
                out.append({'cu': old, 'moi': new, 'src': span_source(pr, after.start(1), after.end(1))})
            break
    return out


def _apply_focus(pr, cert):
    """Lượt đọc lại dòng viết tay (pr.text_focus, câu lệnh tập trung ít đoán hơn): so ngày ký và số vào sổ với lượt đọc cả trang
    của cùng trang. Khác → lấy giá trị đọc lại, hạ độ tin cậy (ô tô vàng) và ghi chú để người kiểm đối chiếu ảnh;
    chỉ lượt đọc lại thấy → thêm với ghi chú. Khớp → đánh dấu doc_lai_khop."""
    tf = getattr(pr, 'text_focus', '') or ''
    if not tf.strip():
        return
    ff = fold(tf)
    m = ISSUE_DATE_PATTERN.search(ff)
    d2 = None
    if m:
        try:
            d2 = date(int(re.sub(r'[\s.]', '', m.group(3))), int(m.group(2)), int(m.group(1)))
        except ValueError:
            d2 = None
    mine = [c for c in cert['ngay_cap'] if (c.get('src') or {}).get('page') == pr.page and not c.get('trong_bien_dong')]
    if d2 and mine:
        c = mine[0]
        if c['value'] != d2:
            cert['issues'].append(f'Ngày cấp trang {pr.page}: hai lượt đọc khác nhau (cả trang {c["value"]}, đọc lại dòng viết tay {d2}) '
                                  f'— lấy {d2}, đối chiếu ảnh')
            c['doc_lai'] = {'ca_trang': c['value'], 'doc_lai': d2}
            c['value'], c['status'] = d2, 'mo'
            c['src'] = dict(c.get('src') or {}, conf=50)
        else:
            c['doc_lai_khop'] = True
    elif d2:
        f = field_span(pr, 0, 0, d2)
        f.update(raw=tf[m.start():m.end()].strip(), status='mo', ngu_canh='đọc lại dòng viết tay', trong_bien_dong=False,
                 src=dict(f['src'], conf=50))
        cert['ngay_cap'].append(f)
        cert['issues'].append(f'Ngày cấp trang {pr.page} chỉ đọc được ở lượt đọc lại dòng viết tay ({d2}): đối chiếu ảnh')
    v2 = None
    mm = REGISTER_NUMBER_2003_PATTERN.search(ff)                 # mẫu 2003: "Số ....00006....QSDĐ" xét trước (chữ "Số" không phải tiền tố)
    if mm:
        v2 = mm.group(1) + ' QSDĐ'
    else:
        mm = REGISTER_BATCH_NUMBER_PATTERN.search(ff)
        if mm and mm.group(1) not in ('so', 's'):
            v2 = tf[mm.start(1):mm.end(1)].upper() + ' ' + re.sub(r'[\s.]', '', mm.group(2))
        else:
            mm = REGISTER_NUMBER_PATTERN.search(ff)
            if mm and re.search(r'[a-z]', mm.group(1)):
                v2 = re.sub(r'\s+', ' ', tf[mm.start(1):mm.end(1)].upper())
    mine = [c for c in cert['so_vao_so'] if (c.get('src') or {}).get('page') == pr.page and not c.get('cu')
            and re.search(r'[A-Z]', str(c.get('value') or ''))]
    if v2 and mine:
        c = mine[0]
        if str(c['value']).replace(' ', '') != v2.replace(' ', ''):
            cert['issues'].append(f'Số vào sổ trang {pr.page}: hai lượt đọc khác nhau (cả trang "{c["value"]}", đọc lại dòng viết tay '
                                  f'"{v2}") — lấy "{v2}", đối chiếu ảnh')
            c['doc_lai'] = {'ca_trang': c['value'], 'doc_lai': v2}
            c['value'], c['status'] = v2, 'mo'
            c['src'] = dict(c.get('src') or {}, conf=50)
        else:
            c['doc_lai_khop'] = True
    elif v2:
        f = field_span(pr, 0, 0, v2)
        f.update(raw=tf[mm.start():mm.end()].strip(), status='mo', cu=False, src=dict(f['src'], conf=50))
        cert['so_vao_so'].append(f)
        cert['issues'].append(f'Số vào sổ trang {pr.page} chỉ đọc được ở lượt đọc lại dòng viết tay ("{v2}"): đối chiếu ảnh')


CADASTRAL_MAP_HEAD_PATTERN = re.compile(r'so\s*do\s*thua\s*dat')


def _check_cadastral_map(pr, ft, cert):
    """Mẫu 2009: phần III sơ đồ in lại số thửa và diện tích ("128\n94.0"). Diện tích thửa ở mục II không thấy trong sơ đồ
    (mà sơ đồ có số khác) → ghi chú xem ảnh; sơ đồ không có số thửa nhưng có số lệch 1 chữ số → ghi chú."""
    hm = CADASTRAL_MAP_HEAD_PATTERN.search(ft)
    if not hm:
        return
    tail = ft[hm.end():]
    stop = AMEND_HEAD_F.search(tail)
    tail = tail[:stop.start()] if stop else tail[:1500]
    floats = {round(float(x.replace(',', '.')), 1) for x in re.findall(r'(?<![\d.,])\d{1,4}[.,]\d(?![\d])', tail)}
    ints = set(re.findall(r'(?<![\d.,])\d{1,4}(?![\d.,])', tail))
    for tp in cert['thua']:
        if tp.get('page') != pr.page or tp.get('mau_2003'):
            continue
        area, number = tp['dien_tich']['value'], tp['so_thua']['value']
        if isinstance(area, (int, float)) and floats and round(float(area), 1) not in floats:
            cert['issues'].append(f'Sơ đồ trang {pr.page} ghi diện tích {", ".join(f"{v:g}" for v in sorted(floats))} '
                                  f'không có {area:g} như mục II: xem ảnh')
        if number and ints and number not in ints:
            near = [n for n in ints if len(n) == len(number) and sum(a != b for a, b in zip(n, number)) == 1]
            if near:
                cert['issues'].append(f'Sơ đồ trang {pr.page} ghi thửa {", ".join(sorted(near))}, mục II ghi {number} (lệch 1 chữ số): xem ảnh')


@loi_rust.choose('parse_gcn_pages')
def parse_gcn_pages(pages, dossier_code=''):
    """Đọc toàn bộ trang GCN; trả cấu trúc certificate với các ứng viên có nguồn."""
    cert = {
        'so_phat_hanh': [], 'so_vao_so': [], 'ngay_cap': [], 'chu': [], 'thua': [], 'dia_chi_thua': [],
        'muc_dich': [], 'thoi_han': [], 'nguon_goc': [], 'bien_dong': [], 'trang': [], 'issues': [], 'dinh_chinh': [],
        'dinh_chinh_ten': [],
    }
    for pr in pages:
        cert['trang'].append({'page': pr.page, 'status': pr.status, 'engine': pr.engine, 'mean_conf': pr.mean_conf,
                              'error': pr.error, 'image': pr.image})
        if pr.status != 'ok':
            cert['issues'].append(f'Trang {pr.page}: {pr.status} {pr.error}'.strip())
            continue
        t = pr.text
        ft = fold(t)
        amend_at = AMEND_HEAD_F.search(ft)
        region = change_region(ft)

        for m in SERIAL_LABEL_PATTERN.finditer(ft):
            f = field_span(pr, m.start(1), m.end(1), _normalize_serial(t[m.start(1):m.end(1)]))
            f['co_nhan'] = True
            f['khop_ma_ho_so'] = dossier_code.replace(' ', '').upper() == f['value'].replace(' ', '')
            f['gan_giong_ma'] = _digits_close(dossier_code, f['value'])
            f['cu'] = _is_old_ctx(ft, m.start(1))
            cert['so_phat_hanh'].append(f)
        for m in SERIAL_RE.finditer(t):
            if any(abs(x['src']['bbox'][0] - (span_source(pr, m.start(1), m.end(1))['bbox'] or [0])[0]) < 5
                   for x in cert['so_phat_hanh'] if x['src'].get('bbox')):
                continue
            f = field_span(pr, m.start(1), m.end(1), _normalize_serial(m.group(1)))
            f['co_nhan'] = False
            f['khop_ma_ho_so'] = dossier_code.replace(' ', '').upper() == f['value'].replace(' ', '')
            f['gan_giong_ma'] = _digits_close(dossier_code, f['value'])
            f['cu'] = _is_old_ctx(ft, m.start(1))
            cert['so_phat_hanh'].append(f)
        seen_vs = set()
        for m in REGISTER_NUMBER_2003_PATTERN.finditer(ft):
            f = field_span(pr, m.start(1), m.end(1), m.group(1) + ' QSDĐ')
            f.update(cu=False, mau_2003=True)
            cert['so_vao_so'].append(f)
            cert['issues'].append(f'Số vào sổ mẫu 2003 viết tay đọc được "{m.group(1)}" (ghi E = "{m.group(1)} QSDĐ"): đối chiếu ảnh')
        for m in REGISTER_BATCH_NUMBER_PATTERN.finditer(ft):
            if m.group(1) in ('so', 's'):            # "Số ....00006" (mẫu 2003): chữ "Số" không phải tiền tố, đã xử lý ở SO_VAO_SO_2003_F
                continue
            val = t[m.start(1):m.end(1)].upper() + ' ' + re.sub(r'[\s.]', '', m.group(2))
            f = field_span(pr, m.start(1), m.end(2), val)
            f['cu'] = _is_old_ctx(ft, m.start())
            cert['so_vao_so'].append(f)
            seen_vs.add(m.start())
        for m in REGISTER_NUMBER_PATTERN.finditer(ft):
            if any(abs(m.start() - s) < 5 for s in seen_vs):
                continue
            f = field_span(pr, m.start(1), m.end(1), re.sub(r'\s+', ' ', t[m.start(1):m.end(1)].upper()))
            f['cu'] = _is_old_ctx(ft, m.start())
            cert['so_vao_so'].append(f)
        # Đính chính số giấy tờ trong phần biến động: "số giấy tờ của Bà Tạ Thị Nháp có sai sót, được đính chính
        # lại là số giấy tờ: 037157000004" → gắn số mới cho chủ cùng tên để khớp với thẻ
        for m in CORRECTION_PATTERN.finditer(ft):
            cert['dinh_chinh'].append({'ten': re.sub(r'\s+', ' ', t[m.start(1):m.end(1)].strip()), 'so': m.group(2),
                                       'src': span_source(pr, m.start(2), m.end(2))})
        for m in ISSUE_DATE_PATTERN.finditer(ft):
            try:
                d = date(int(re.sub(r'[\s.]', '', m.group(3))), int(m.group(2)), int(m.group(1)))
            except ValueError:
                d = None
            f = field_span(pr, m.start(), m.end(), d)
            f['ngu_canh'] = t[max(0, m.start() - 60):m.start()].replace('\n', ' ').strip()[-60:]
            f['trong_bien_dong'] = _inside_change_region(region, m.start())
            cert['ngay_cap'].append(f)
        if not cert['ngay_cap']:
            # Ngày/tháng viết tay thường không đọc được, chỉ còn năm in sẵn → ghi gợi ý cho người kiểm, không điền D
            pm = next((m for m in ISSUE_DATE_PART_PATTERN.finditer(ft) if '[' in m.group(0)
                       and not _inside_change_region(region, m.start())), None)
            if pm:
                part_2 = [f'{recipient} {g}' for recipient, g in (('ngày', pm.group(1)), ('tháng', pm.group(2)), ('năm', pm.group(3))) if '[' not in g]
                missing = [recipient for recipient, g in (('ngày', pm.group(1)), ('tháng', pm.group(2)), ('năm', pm.group(3))) if '[' in g]
                cert['issues'].append(f'Ngày cấp trang {pr.page}: đọc được {", ".join(part_2)}; {", ".join(missing)} viết tay không đọc được '
                                      '— xem ảnh để điền D')
            for m in ISSUE_YEAR_PATTERN.finditer(ft):
                if pm:
                    break
                if _inside_change_region(region, m.start()):
                    continue
                raw = t[m.start():m.end()].replace('\n', ' ').strip()
                cert['issues'].append(f'Ngày cấp: chỉ đọc được năm {m.group(3)} ở trang {pr.page} ("{raw[:40]}"), '
                                      f'ngày/tháng có thể viết tay — xem ảnh để điền D')
                break
        page_owners = _owners_from(pr, ft, region)
        cert['chu'] += page_owners
        for m in MR_MRS_HOUSEHOLD_PATTERN.finditer(ft):
            line = ft[m.start(1):m.end(1)]
            sn_m = BIRTH_YEAR_PATTERN.search(line)
            end_2 = min([x.start() for x in (AFTER_NAME_PATTERN.search(line), sn_m, GCN_BIRTH_DATE_PATTERN.search(line), GCN_ID_PATTERN.search(line)) if x]
                      or [len(line)])
            ns_m = GCN_BIRTH_DATE_PATTERN.search(line)
            all = [x for x in re.split(r'\s*(?:\+|,|\bva\b)\s*', line[:end_2]) if x.strip()]
            for part in all:
                st = ft.find(part, m.start(1))
                name = re.sub(r'\s+', ' ', t[st:st + len(part)].strip(' .:'))
                if len(name.split()) < 2 or not name[0].isupper():
                    continue
                # "Hộ ông/bà: A", "Hộ ông bà: A": OWNER_RE đã nhận "bà: A" (danh xưng sai — K thành Nữ, không phải hộ) → sửa bản ghi
                # đó, không thêm người trùng
                trung = next((o for o in page_owners if norm_name(o['value']) == norm_name(name) and not o.get('la_ho')
                              and fold(o.get('tien_to') or '') == 'ba' and '(' not in ft[m.start():m.start(1)]), None)
                if trung is not None:
                    trung.update(tien_to='Hộ ông (bà)', la_ho=True)
                    continue
                f = field_span(pr, st, st + len(part), name)
                f.update(tien_to='Hộ ông (bà)', sinh_nam='', ngay_sinh=None, so_giay_to='', la_ho=True, ho_gia_dinh=False,
                         trong_bien_dong=_inside_change_region(region, m.start()), dia_chi='')
                if len(all) == 1:                 # một người trên dòng: năm sinh / ngày sinh ghi sau tên là của người đó
                    f['ngay_sinh'] = parse_date(ns_m.group(1)) if ns_m else None
                    f['sinh_nam'] = sn_m.group(1) if sn_m else str(f['ngay_sinh'].year) if f['ngay_sinh'] else ''
                if not f['trong_bien_dong']:
                    stop = LAND_PARCEL_HEAD_PATTERN.search(ft, m.end())
                    tm = PERMANENT_RESIDENCE_PATTERN.search(ft, m.end(), max(m.end(), min(stop.start() if stop else len(ft), m.end() + 700)))
                    if tm:
                        f['dia_chi'] = re.sub(r'\s+', ' ', t[tm.start(1):tm.end(1)]).strip(' .,')
                cert['chu'].append(f)
        # Phần biến động (bảng có mã QR) đôi khi bản 'vie' bỏ sót cả đoạn; lấy từ bản phụ 'vie+eng' nếu bản chính không có
        alt0 = pr.alt if getattr(pr, 'alt', None) and pr.alt.text else None
        if alt0:
            fa0 = fold(alt0.text)
            alt_region = change_region(fa0)
            if alt_region and not any(o['trong_bien_dong'] for o in page_owners):
                extra = [o for o in _owners_from(alt0, fa0, alt_region) if o['trong_bien_dong']]
                for o in extra:
                    o['nguon_doc'] = 'vie+eng'
                cert['chu'] += extra
                if extra:
                    cert['issues'].append(f'Trang {pr.page}: người trong phần biến động lấy từ lượt đọc phụ (vie+eng), tên có thể thiếu dấu')
            for m in CORRECTION_PATTERN.finditer(fa0):
                if not any(x['so'] == m.group(2) for x in cert['dinh_chinh']):
                    cert['dinh_chinh'].append({'ten': re.sub(r'\s+', ' ', alt0.text[m.start(1):m.end(1)].strip()), 'so': m.group(2),
                                               'src': span_source(alt0, m.start(2), m.end(2))})
        parcel = _all_patterns(pr, ft, PARCEL_PATTERN)
        sheet = _all_patterns(pr, ft, SHEET_PATTERN)
        area_2 = _all_patterns(pr, ft, AREA_PATTERN, 1, parse_area)
        # "Thửa đất được tách ra từ thửa đất số 179, tờ bản đồ số 63" (mục ghi chú) là thửa gốc lịch sử,
        # không phải thửa cấp trên GCN này → bỏ bộ đó, ghi chú cho người kiểm
        hist_idx = set()
        for i, m in enumerate(PARCEL_PATTERN.finditer(ft)):
            ctx = ft[max(0, m.start() - 45):m.start()]
            if re.search(r'tach\s*(?:ra|thua)?\s*t[a-z]{1,2}\b', ctx):   # "tách ra từ" / "Tách thửa từ" (OCR hay thành "tir", "tu'")
                hist_idx.add(i)
                cert['issues'].append(f'GCN ghi thửa gốc "tách (ra) từ thửa số {m.group(1)}" ở trang {pr.page}: không tính là thửa cấp')
        # Bản đọc phụ (vie+eng) bù trường số khi bản chính (vie) đọc hỏng, ví dụ "tờ bản đồ số: %4"
        alt = pr.alt if getattr(pr, 'alt', None) and pr.alt.text else None
        fa = fold(alt.text) if alt else ''
        parcel_a = _all_patterns(alt, fa, PARCEL_PATTERN) if alt else []
        sheet_a = _all_patterns(alt, fa, SHEET_PATTERN) if alt else []
        area_a = _all_patterns(alt, fa, AREA_PATTERN, 1, parse_area) if alt else []

        def pick_num(main, sub, i):
            if i < len(main) and main[i]['value'] not in ('', None):
                return main[i]
            if i < len(sub) and sub[i]['value'] not in ('', None):
                f = dict(sub[i])
                f['nguon_doc'] = 'vie+eng'
                return f
            return empty_field(pr)

        rows2009, head2009 = _table_2009(t, ft)
        head2003 = TABLE_2003_HEAD_PATTERN.search(ft)
        strip_title = [s for s in (head2009, head2003 and head2003.span()) if s]   # nhãn trong tiêu đề bảng không phải giá trị
        if rows2009:
            # Mỗi dòng bảng là một thửa: tờ/thửa/diện tích, mục đích → mã, thời hạn, nguồn gốc theo dòng (validate ghi Z/AA/AB theo
            # thửa). "Tổng diện tích" và nhãn rời trên trang không tạo bộ thửa riêng.
            for row in rows2009:
                def o(k, conv=None):
                    if k not in row:
                        return empty_field(pr)
                    raw = t[row[k][0]:row[k][1]]
                    return field_span(pr, *row[k], conv(raw) if conv else None)
                area_pattern = o('dt', parse_area)
                if area_pattern['raw'] and area_pattern['value'] is None:
                    area_pattern['value'] = ''
                md = o('md')
                md['ma'] = _land_code(md['raw'])
                cert['thua'].append({'so_thua': o('thua'), 'so_to': o('to'), 'dien_tich': area_pattern, 'page': pr.page, 'bang_2009': True,
                                     'muc_dich': md, 'thoi_han': o('th'), 'nguon_goc': o('ng')})
            tm = TOTAL_AREA_PATTERN.search(ft)
            total = parse_area(t[tm.start(1):tm.end(1)]) if tm else None
            table = round(sum(parse_area(t[r['dt'][0]:r['dt'][1]]) or 0 for r in rows2009), 2)
            if total is not None and abs(total - table) > 0.11:
                cert['issues'].append(f'Bảng thửa trang {pr.page}: "Tổng diện tích {tm.group(1)} m²" KHÁC tổng các dòng {table:g} m² '
                                      '— OCR có thể đọc sai số hoặc sót dòng, xem ảnh')
        else:
            for i in range(max(len(parcel), len(sheet), len(area_2), len(parcel_a), len(sheet_a), len(area_a))):
                if i in hist_idx:
                    continue
                cert['thua'].append({
                    'so_thua': pick_num(parcel, parcel_a, i),
                    'so_to': pick_num(sheet, sheet_a, i),
                    'dien_tich': pick_num(area_2, area_a, i),
                    'page': pr.page,
                })
        rows2003 = _table_2003(t, ft)
        if rows2003:
            got, residential_cells, before = {}, [], None
            for sheet_number, parcel_number, raw_area, md_raw, sp in rows2003:
                if sp.get('ghi'):
                    cert['issues'].append(f'Mẫu 2003: tờ {sheet_number} / thửa {parcel_number} lấy theo chữ "{sp["ghi"]}" trong bảng (viết tay / '
                                          'lẫn tên thôn) — đối chiếu ảnh')
                elif not sheet_number and not parcel_number and before and before[0]:
                    # dòng loại đất kế tiếp không ghi tờ/thửa: cùng thửa với dòng trên (đã lấy số từ phần ghi thêm)
                    sheet_number, parcel_number, sp = before[0], before[1], {**sp, 'to': before[2]['to'], 'thua': before[2]['thua']}
                before = (sheet_number, parcel_number, sp)
                key = (sheet_number, parcel_number)
                area = parse_area(raw_area)
                if key not in got:
                    got[key] = {'so_thua': field_span(pr, *sp['thua'], parcel_number), 'so_to': field_span(pr, *sp['to'], sheet_number),
                                'dien_tich': field_span(pr, *sp['dt'], area if area is not None else ''),
                                'page': pr.page, 'mau_2003': True, 'muc_dich_ds': []}
                    cert['thua'].append(got[key])
                elif area is not None:            # cùng thửa, nhiều loại sử dụng → diện tích thửa = tổng
                    cur = got[key]['dien_tich']
                    cur['value'] = round((cur['value'] or 0) + area, 2)
                    cur['raw'] = f"{cur['raw']}+{raw_area}"
                f = field_span(pr, *sp['md'], md_raw)
                new_code = OLD_SYMBOL_CODE.get(old_symbol_key(md_raw), '')
                f.update(raw=md_raw, ma=new_code or _land_code(md_raw), dien_tich=area, ky_hieu_cu=True, quy_doi=bool(new_code))
                cert['muc_dich'].append(f)
                got[key]['muc_dich_ds'].append(f)          # loại đất theo thửa: loại 1 → Z/AA, loại 2 → AE/AF của thửa đó
                if area is None:
                    cert['issues'].append(f'Mẫu 2003: diện tích "{raw_area}" của loại "{md_raw}" không đọc được số — xem ảnh để điền AA/AF')
                if not sheet_number and not parcel_number and sp.get('o_to') is not None:
                    residential_cells.append(sp['o_to'].strip(' -–—'))
            if residential_cells:
                write = ', '.join(f'"{x}"' for x in dict.fromkeys([x for x in residential_cells if x]))
                cert['issues'].append('Mẫu 2003: bảng không ghi số tờ/thửa' + (f' (cột tờ ghi {write})' if write else '')
                                      + ' — điền T/U theo hồ sơ, bản đồ')
            kh = list(dict.fromkeys([m['raw'] for m in cert['muc_dich'] if m.get('ky_hieu_cu')]))
            decode = '; '.join(f'"{k}" = {OLD_SYMBOL[old_symbol_key(k)]} → {OLD_SYMBOL_CODE.get(old_symbol_key(k)) or "chưa có mã"}'
                             for k in kh if old_symbol_key(k) in OLD_SYMBOL)
            cert['issues'].append('GCN mẫu 2003: mục đích ghi ký hiệu cũ (' + ', '.join(kh) + ')'
                                  + (f' — {decode}' if decode else '') + '; Z/AE đã quy đổi sang mã hiện hành, người kiểm xem lại')
            tm = TOTAL_AREA_2003_PATTERN.search(ft)
            total = parse_area(tm.group(1)) if tm else None
            table = round(sum(x['dien_tich']['value'] or 0 for x in got.values()), 2)
            if total is not None and abs(total - table) > 0.11:
                cert['issues'].append(f'Mẫu 2003: tổng "được quyền sử dụng {tm.group(1)} m²" KHÁC tổng bảng {table:g} m² '
                                      '— OCR có thể đọc sai số, xem ảnh trước khi dùng AA/AF')
        if alt:
            have = {f['value'].replace(' ', '') for f in cert['so_phat_hanh']}
            for m in SERIAL_LABEL_PATTERN.finditer(fa):
                val = re.sub(r'\s+', ' ', alt.text[m.start(1):m.end(1)].upper())
                if val.replace(' ', '') not in have:
                    f = field_span(alt, m.start(1), m.end(1), val)
                    f.update(co_nhan=True, khop_ma_ho_so=dossier_code.replace(' ', '').upper() == val.replace(' ', ''),
                             gan_giong_ma=_digits_close(dossier_code, val), nguon_doc='vie+eng')
                    cert['so_phat_hanh'].append(f)
                    have.add(val.replace(' ', ''))
            if not cert['ngay_cap']:
                for m in ISSUE_DATE_PATTERN.finditer(fa):
                    try:
                        d = date(int(re.sub(r'[\s.]', '', m.group(3))), int(m.group(2)), int(m.group(1)))
                    except ValueError:
                        continue
                    f = field_span(alt, m.start(), m.end(), d)
                    f['ngu_canh'] = alt.text[max(0, m.start() - 60):m.start()].replace('\n', ' ').strip()[-60:]
                    f['trong_bien_dong'] = False
                    f['nguon_doc'] = 'vie+eng'
                    cert['ngay_cap'].append(f)
        page_dc = _all_patterns(pr, ft, ADDRESS_PATTERN)
        if not page_dc:
            page_dc = [f for f in [_address_2003(pr, ft)] if f]
        cert['dia_chi_thua'] += page_dc
        for f in _all_patterns(pr, ft, LAND_USE_PATTERN, skip=strip_title):
            low = fold(f['raw'])
            if low.strip(' |').startswith(('va ', 'thoi han')) or 'phan ghi them' in low:
                continue                         # câu lưu ý in sẵn ("...mục đích sử dụng và người sử dụng khu đất") / tiêu đề bảng 2003
            code = next((c for k, c in LAND_USE_TO_CODE.items() if k in low), '')
            if not code:
                mm = LAND_CODE_RE.search(f['raw'].upper())
                code = mm.group(1) if mm else ''
            f['ma'] = code                       # rỗng nếu ký hiệu cũ/khó đọc: giữ nguyên văn, không tự đổi mã
            cert['muc_dich'].append(f)
        for m in LAND_USE_CODE_AREA_RE.finditer(ft):   # "(ODT): 100 m². ... (CLN): 281 m²." → loại 1 vào Z/AA, loại 2 vào AE/AF
            line_start = t.rfind('\n', 0, m.start()) + 1
            code, area = m.group(1).upper(), parse_area(m.group(2))
            if any(x.get('ma') == code and x.get('dien_tich') == area for x in cert['muc_dich']):
                continue                         # LLM chép lặp dòng ("...đất (ODT): 100 m²" rồi "Đất ở đô thị (ODT): 100 m²")
            f = field_span(pr, line_start, m.end(2), code)
            f.update(raw=t[line_start:m.end(2)].strip(), ma=code, dien_tich=area)
            cert['muc_dich'].append(f)
        for m in LAND_TYPE_PATTERN.finditer(ft):        # mẫu 2024: từng loại đất kèm diện tích riêng, theo thứ tự in
            line_raw = t[m.start(1):m.end(1)]
            for part in re.split(r'[;]', line_raw):
                pm = LAND_TYPE_PART_RE.search(part)
                if pm:
                    name, area = pm.group(1).strip(' ,.:'), parse_area(pm.group(2))
                else:                            # "Loại đất: Đất ở tại đô thị," (một loại, không ghi diện tích riêng)
                    name, area = part.strip(' ,.:'), None
                code = _land_code(name)
                if not code and not pm:
                    continue
                f = field_span(pr, m.start(1), m.end(1), name)
                f['raw'] = part.strip()
                f['ma'] = code
                f['dien_tich'] = area
                cert['muc_dich'].append(f)
        cert['thoi_han'] += _all_patterns(pr, ft, TERM_PATTERN, skip=strip_title)
        cert['nguon_goc'] += _all_patterns(pr, ft, ORIGIN_PATTERN, skip=strip_title)
        # Biến động / đính chính: từng mốc ngày sau tiêu đề
        if amend_at:
            base = amend_at.end()
            body = t[base:region[1]]                  # tới hết phần Những thay đổi (trang đôi: bìa trước nằm sau)
            dates = list(AMEND_DATE_RE.finditer(body))
            # Mẫu hai cột "Nội dung thay đổi | Xác nhận của cơ quan": nội dung in TRƯỚC ngày ký (ngày nằm ở cột xác nhận bên phải) —
            # đoạn trước ngày đầu tiên có câu chuyển quyền thì mỗi mốc lấy đoạn đứng trước ngày của nó (07/11/2026, AA 01000022 Tam
            # Kiệu: trước đó sự kiện chỉ chứa khối chữ ký "CHI NHÁNH … PHÓ GIÁM ĐỐC", không nhận ra người nhận → O trống)
            before_date = bool(dates) and bool(TRANSFER_KW_RE.search(fold(body[:dates[0].start()])))
            for i, dm in enumerate(dates):
                if before_date:
                    content = body[dates[i - 1].end() if i else 0:dm.start()].strip().replace('\n', ' ')
                else:
                    end = dates[i + 1].start() if i + 1 < len(dates) else len(body)
                    content = body[dm.end():end].strip().replace('\n', ' ')
                if len(content) < 15:
                    continue
                ev = field_span(pr, base + dm.start(1), base + dm.end(1), parse_date(dm.group(1).replace(' ', '')))
                ev['noi_dung'] = content[:600]
                ev['ten'] = [re.sub(r'\s+', ' ', m.group(2)) for m in OWNER_RE.finditer(content)]
                ev['so_giay_to'] = [re.sub(r'\s', '', m.group(1)) for m in GCN_ID_PATTERN.finditer(fold(content))]
                ev['ten_cuoi'] = _name_after_last_transfer(content)
                cert['bien_dong'].append(ev)
            if not dates:                    # LLM bỏ dòng ngày → mỗi câu chuyển quyền là một sự kiện (không ngày), đúng thứ tự in
                fb = fold(body)
                marks = list(TRANSFER_KW_RE.finditer(fb))
                for i, km in enumerate(marks):
                    end = marks[i + 1].start() if i + 1 < len(marks) else min(len(body), km.start() + 600)
                    content = body[km.start():end].strip().replace('\n', ' ')
                    if len(content) < 15:
                        continue
                    ev = field_span(pr, base + km.start(), base + km.end(), None)
                    ev['value'] = None
                    ev['noi_dung'] = content[:600]
                    ev['ten'] = [re.sub(r'\s+', ' ', m.group(2)) for m in OWNER_RE.finditer(content)]
                    ev['so_giay_to'] = [re.sub(r'\s', '', m.group(1)) for m in GCN_ID_PATTERN.finditer(fold(content))]
                    ev['ten_cuoi'] = _name_after_last_transfer(content)
                    cert['bien_dong'].append(ev)
            cert['dinh_chinh_ten'] += _name_correction(pr, base, region[1])
        if MAP_EXCERPT_PATTERN.search(ft) and not sheet:
            cert['issues'].append(f'Trang {pr.page}: GCN ghi "Mảnh trích đo" thay cho tờ bản đồ — không phải số tờ, để trống T (U vẫn là số thửa)')
        _apply_focus(pr, cert)
        _check_cadastral_map(pr, ft, cert)
    for dc in cert['dinh_chinh']:
        key = norm_name(dc['ten'])
        for o in cert['chu']:
            if norm_name(o['value']) == key:
                o['so_giay_to_dinh_chinh'] = dc['so']
        cert['issues'].append(f'Biến động đính chính số giấy tờ của "{dc["ten"]}" thành {dc["so"]}: nhập theo số mới nếu thẻ khớp')
    # Bộ thửa chỉ có tờ (thiếu cả số thửa lẫn diện tích) thường là tờ nhắc lại ở trang ghi chú: bỏ khi đã có bộ đủ
    complete = [t for t in cert['thua'] if t['so_thua']['value'] and t['dien_tich']['value'] not in ('', None)]
    partial = [t for t in cert['thua'] if t not in complete and not t['so_thua']['value'] and t['dien_tich']['value'] in ('', None)]
    if complete and partial:
        cert['thua'] = [t for t in cert['thua'] if t not in partial]
        cert['issues'].append('Bỏ ' + str(len(partial)) + ' bộ thửa chỉ đọc được tờ bản đồ (trang ' +
                              ', '.join(str(t['page']) for t in partial) + '), đã có bộ đủ số thửa/diện tích')
    # Cùng số thửa (tờ trùng hoặc một bên trống) đọc ở nhiều chỗ (bảng mẫu 2003 + trang bổ sung): gộp, bù trường trống
    merged = []
    for tp in cert['thua']:
        same = next((x for x in merged if x['so_thua']['value'] and x['so_thua']['value'] == tp['so_thua']['value']
                     and (not x['so_to']['value'] or not tp['so_to']['value'] or x['so_to']['value'] == tp['so_to']['value'])), None)
        if same is None:
            merged.append(tp)
            continue
        for k in ('so_to', 'dien_tich'):
            if same[k]['value'] in ('', None) and tp[k]['value'] not in ('', None):
                same[k] = tp[k]
        for k in ('muc_dich_ds', 'muc_dich', 'thoi_han', 'nguon_goc', 'mau_2003', 'bang_2009'):   # loại đất theo thửa của bảng
            if k in tp and not same.get(k):
                same[k] = tp[k]
    cert['thua'] = merged
    if not cert['so_phat_hanh']:
        # GCN bìa đỏ cũ in số phát hành dọc gáy bìa ("Số AN 700002"): đã thử xoay/tách kênh màu, Tesseract không đọc được
        cert['issues'].append('Không đọc được số phát hành GCN (GCN bìa đỏ cũ in số dọc trên bìa: xem ảnh để điền C)')
    if not cert['ngay_cap']:
        cert['issues'].append('Không đọc được ngày cấp')
    if not cert['thua']:
        cert['issues'].append('Không đọc được thửa đất số / tờ bản đồ / diện tích')
    return cert


def to_jsonable(obj):
    if isinstance(obj, dict):
        return {k: to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [to_jsonable(v) for v in obj]
    if isinstance(obj, date):
        return obj.isoformat()
    return obj
