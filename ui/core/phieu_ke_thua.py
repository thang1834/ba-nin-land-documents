"""
Phiếu kê thửa của trang Nhập đơn (24/11/2026 — người dùng: in cho bà con một phiếu có cột STT, Tờ, Thửa, Diện tích, Xứ đồng để tự ghi
các thửa của mình, rồi đọc phiếu đã ghi để đỡ gõ Tờ / Thửa của đơn nhiều thửa). Mã chung của máy chủ giao diện 8501
(ui/api/routers/nhap_don_phieu.py) và máy chủ trung tâm (trung_tam/routers/nhap_don_phieu.py).

- tao_phieu: Word (python-docx) A4 — tiêu đề, họ tên chủ (có thì in, không thì dòng chấm), bảng kẻ ô to (dòng ~12 mm, chữ 14 pt) để
  viết tay dễ đọc; số STT in sẵn (mốc dòng cho lượt đọc RapidOCR). Trang 1 có SO_DONG_TRANG_DAU dòng, mỗi trang sau (đầu trang "tiếp
  theo" + tiêu đề cột lặp lại) SO_DONG_TRANG_SAU dòng, STT nối tiếp. In / PDF qua don_dang_ky.form_html như đơn (phông Times New Roman).
- doc_phieu: ảnh JPEG / PNG hoặc PDF (mỗi trang một ảnh) → các dòng {trang, stt, to, thua, nghi}. Từ 27/11/2026 (người dùng chốt:
  RapidOCR trước, chỉ gửi LLM khi không chắc) RapidOCR đọc cả trang trước (ocr/toa_do.row_frames — tìm cột theo tiêu đề "Tờ", "Thửa",
  dòng theo số STT in sẵn); chỉ dòng có ô không chắc (điểm thấp, không phải số, chữ lệch giữa hai dòng) mới gửi model OCR (LLM, cấu hình
  config.LLM_PROVIDERS như OCR hồ sơ — ocr/llm_ocr.transcribe với câu lệnh riêng, trả JSON): ảnh cắt đúng dòng đó (hai ô Tờ + Thửa); trang
  nhiều dòng không chắc (quá SO_DONG_CAT_TOI_DA) hay RapidOCR không thấy bảng / không thấy dòng nào thì gửi cả trang một lần. Ô RapidOCR
  đọc chắc giữ nguyên. Không có khóa / model không trả lời → giữ kết quả RapidOCR, ô không chắc vẫn đánh dấu. Chỉ đọc Tờ và Thửa: diện
  tích, xứ đồng không đọc (diện tích trang tự điền theo danh sách phân loại như khi gõ tay). `nghi` = ô đọc không chắc để trang tô màu
  cho người nhập soát.
- Ảnh chỉ nằm trong bộ nhớ và thư mục tạm của lần đọc (xóa ngay), không ghi log; câu lỗi tiếng Việt không lộ lỗi thư viện / nhà cung cấp.
"""

import io
import json
import re
import tempfile
from pathlib import Path

from docx import Document
from docx.enum.table import WD_ROW_HEIGHT_RULE
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt

from core import paths

config = paths.config

TITLE = 'PHIẾU KÊ THỬA ĐẤT'
COLUMNS = ('STT', 'Tờ', 'Thửa', 'Diện tích (m²)', 'Xứ đồng')
COLUMN_WIDTHS_MM = (14, 30, 30, 34, 72)          # tổng 180 = A4 210 trừ lề 15 + 15
ROW_HEIGHT_MM = 12                        # dòng viết tay
FONT_SIZE = 14
FIRST_PAGE_ROWS = 15                  # trang 1: tiêu đề + họ tên + lời dặn chiếm ~45 mm
LATER_PAGE_ROWS = 18                  # trang sau: một dòng "tiếp theo" rồi bảng
MAX_PAGES = 10
DEFAULT_PAGES = 2                   # một tờ in hai mặt (28/11/2026, người dùng: "để 2 mặt luôn … nhà nào nhiều thửa còn điền được")
NAME_BLANK = '…' * 22                      # vừa một dòng cùng chữ "Họ và tên:" (30 dấu thì tràn xuống dòng dưới)
INSTRUCTIONS = ('Mỗi thửa ghi một dòng: số tờ bản đồ, số thửa, diện tích (m²), xứ đồng (tên cánh đồng để tự nhớ). Viết số rõ ràng, '
           'mỗi ô một số, không viết tràn sang ô bên cạnh.')

MAX_UPLOAD_BYTES = 25 * 1024 * 1024           # một lần tải lên
MAX_PAGE_IMAGES = 10                      # trang ảnh mỗi lần đọc (PDF nhiều trang tính từng trang)
PDF_RENDER_SCALE = 2.0                          # PDF → ảnh: 2 × 72 dpi (A4 ~1190 × 1684 px — đủ cho model OCR và RapidOCR)
MAX_IMAGE_SIDE = 2500                      # cạnh dài ảnh trang giữ trong bộ nhớ (model OCR gửi 2000, RapidOCR 1400): PDF của app quét đặt trang
                                        # bằng cỡ điểm ảnh (3000 × 4000 pt) hay ảnh 50–200 MP không thành 10 ảnh vài trăm MB (kiểm chéo #713)
MAX_IMAGE_PIXELS = 60_000_000            # PNG / WebP không giải mã thu nhỏ được: quá số điểm ảnh này thì từ chối (JPEG giải mã thu nhỏ)
IMAGE_FORMATS = ('JPEG', 'PNG', 'WEBP')   # chỉ mở các dạng này (JPEG gồm cả MPO của máy ảnh) — không để Pillow thử mọi dạng (EPS gọi Ghostscript, …)
CONFIDENT_SCORE = 0.9                         # RapidOCR: ô có điểm thấp hơn → đọc không chắc
MAX_CROPPED_ROWS = 4                  # trang có nhiều dòng không chắc hơn → gửi model cả trang một lần thay vì từng dòng cắt
MAX_LLM_CALLS = 12                     # lần gọi model tối đa mỗi lượt đọc (10 trang × vài dòng — cửa Rust cắt yêu cầu ở 600 giây)
TOO_MANY_PAGES_MESSAGE = f'Mỗi lần đọc tối đa {MAX_PAGE_IMAGES} trang phiếu — chia thành nhiều lần.'
_VALID_NUMBER_RE = re.compile(r'^\d{1,4}[A-Za-z]?$')

PROMPT = (
    'Ảnh là PHIẾU KÊ THỬA ĐẤT: một bảng có các cột STT | Tờ | Thửa | Diện tích (m²) | Xứ đồng. Số STT in sẵn; các ô còn lại do người dân '
    'viết tay. CHỈ đọc hai cột Tờ (số tờ bản đồ) và Thửa (số thửa) của từng dòng có viết. Trả lời đúng MỘT mảng JSON, không markdown, '
    'không giải thích; mỗi dòng có viết là một phần tử {"stt": số STT in sẵn của dòng, "to": "chữ trong ô Tờ", "thua": "chữ trong ô '
    'Thửa", "khong_chac": danh sách ô viết mờ / khó đọc / không chắc, gồm "to" và / hoặc "thua"}. Chép đúng từng chữ số, TUYỆT ĐỐI không '
    'đoán, không bịa; ô trống ghi "". Bỏ dòng mà cả ô Tờ lẫn ô Thửa đều trống. Không đọc cột Diện tích và Xứ đồng. Không có dòng nào '
    'thì trả [].'
)
ROW_PROMPT = (
    'Ảnh là MỘT dòng cắt từ bảng PHIẾU KÊ THỬA ĐẤT, gồm hai ô viết tay: ô bên trái là Tờ (số tờ bản đồ), ô bên phải là Thửa (số '
    'thửa). Trả lời đúng MỘT đối tượng JSON, không markdown, không giải thích: {"to": "chữ trong ô Tờ", "thua": "chữ trong ô Thửa", '
    '"khong_chac": danh sách ô viết mờ / khó đọc / không chắc, gồm "to" và / hoặc "thua"}. Chép đúng từng chữ số, TUYỆT ĐỐI không đoán, '
    'không bịa; ô trống ghi "".'
)


class ParcelSheetError(ValueError):
    """Lỗi có câu tiếng Việt cho người dùng; thuộc tính ma / trang_thai: mã lỗi và mã HTTP của trả lời (tệp không phải ảnh / PDF → 415, quá lớn →
    413, quá nhiều trang / không đọc được bằng cách nào → 422)."""

    def __init__(self, message, code='khong_doc_duoc', status=422):
        super().__init__(message)
        self.code, self.status = code, status


# ---------------------------------------------------------------------------------------------------------------------------------
# In phiếu
# ---------------------------------------------------------------------------------------------------------------------------------
def row_count(page_count):
    """Tổng số dòng của phiếu `page_count` trang."""
    return FIRST_PAGE_ROWS + LATER_PAGE_ROWS * (max(1, page_count) - 1)


def _paragraph(parent, text='', bold=False, italic=False, size=FONT_SIZE, alignment=None, space_before=0, space_after=4, page_break=False):
    paragraph = parent.add_paragraph()
    paragraph_format = paragraph.paragraph_format
    paragraph_format.alignment = alignment
    paragraph_format.space_before, paragraph_format.space_after = Pt(space_before), Pt(space_after)
    paragraph_format.line_spacing = 1.0
    paragraph_format.page_break_before = page_break or None
    run = paragraph.add_run(text or ' ')
    run.bold, run.italic, run.font.size = bold or None, italic or None, Pt(size)
    return paragraph


def _cell(cell, text, bold=False, alignment=WD_ALIGN_PARAGRAPH.CENTER, size=FONT_SIZE, padding=8):
    """Ghi một ô: bỏ đoạn trống sẵn, một đoạn có khoảng trên / dưới `padding` pt (form_html dựng bề cao dòng từ đây — không đọc trHeight)."""
    first = cell.paragraphs[0]
    first._p.getparent().remove(first._p)
    _paragraph(cell, text, bold=bold, size=size, alignment=alignment, space_before=padding, space_after=padding)
    cell_props = cell._tc.get_or_add_tcPr()
    vertical_align = OxmlElement('w:vAlign')
    vertical_align.set(qn('w:val'), 'center')
    cell_props.append(vertical_align)


def _table(document, start, end):
    """Bảng một trang: tiêu đề cột + các dòng STT start..end (in sẵn số)."""
    table = document.add_table(rows=1 + end - start + 1, cols=len(COLUMNS))
    table.style = document.styles['Table Grid']
    table.autofit = False
    for column, width in zip(table.columns, COLUMN_WIDTHS_MM):
        column.width = Mm(width)
        for cell in column.cells:
            cell.width = Mm(width)
    for cell, text in zip(table.rows[0].cells, COLUMNS):
        _cell(cell, text, bold=True, size=12, padding=4)
    for row_number, row in enumerate(table.rows[1:], start):
        row.height, row.height_rule = Mm(ROW_HEIGHT_MM), WD_ROW_HEIGHT_RULE.AT_LEAST
        row._tr.get_or_add_trPr().append(OxmlElement('w:cantSplit'))
        for column_index, cell in enumerate(row.cells):
            _cell(cell, str(row_number) if column_index == 0 else '', size=12 if column_index == 0 else FONT_SIZE)
    return table


def create_sheet(owner_name='', page_count=DEFAULT_PAGES):
    """Phiếu kê thửa `page_count` trang (1–SO_TRANG_TOI_DA) → Document. owner_name: họ tên chủ in sẵn (in hoa), trống → dòng chấm để viết tay."""
    page_count = max(1, min(int(page_count or DEFAULT_PAGES), MAX_PAGES))
    name = ' '.join(str(owner_name or '').split()).upper()
    doc = Document()
    section = doc.sections[0]
    section.page_width, section.page_height = Mm(210), Mm(297)
    section.top_margin = section.bottom_margin = section.left_margin = section.right_margin = Mm(15)
    style = doc.styles['Normal']
    style.font.name, style.font.size = 'Times New Roman', Pt(FONT_SIZE)
    style.element.get_or_add_rPr().get_or_add_rFonts().set(qn('w:eastAsia'), 'Times New Roman')
    center = WD_ALIGN_PARAGRAPH.CENTER
    _paragraph(doc, TITLE, bold=True, size=18, alignment=center, space_after=10)
    _paragraph(doc, f'Họ và tên: {name or NAME_BLANK}', bold=bool(name), space_after=6)
    _paragraph(doc, INSTRUCTIONS, italic=True, size=11, space_after=8)
    _table(doc, 1, FIRST_PAGE_ROWS)
    start = FIRST_PAGE_ROWS + 1
    for page in range(2, page_count + 1):
        _paragraph(doc, f'{TITLE} (tiếp theo — trang {page}/{page_count})' + (f' — {name}' if name else ''), bold=True, size=12,
              alignment=center, space_after=8, page_break=True)
        _table(doc, start, start + LATER_PAGE_ROWS - 1)
        start += LATER_PAGE_ROWS
    return doc


def file_name(owner_name=''):
    """Tên file Word của phiếu: Phieu_ke_thua[_<họ tên>].docx."""
    name = '_'.join(str(owner_name or '').split())
    name = re.sub(r'[\\/:*?"<>|]', '', name)[:60]
    return f'Phieu_ke_thua{"_" + name if name else ""}.docx'


# ---------------------------------------------------------------------------------------------------------------------------------
# Đọc phiếu đã ghi
# ---------------------------------------------------------------------------------------------------------------------------------
def _pdf_page_image(page):
    """Một trang PDF → ảnh RGB, cạnh dài ≤ CANH_TOI_DA (trang khổ lớn thì hạ tỉ lệ dựng thay vì dựng to rồi thu)."""
    width, height = page.get_size()
    scale = min(PDF_RENDER_SCALE, MAX_IMAGE_SIDE / max(width, height, 1))
    return page.render(scale=scale).to_pil().convert('RGB')


def page_images(data):
    """Tệp tải lên (bytes) → [ảnh PIL RGB, cạnh dài ≤ CANH_TOI_DA] — PDF mỗi trang một ảnh (pypdfium2), ảnh (DINH_DANG_ANH) thì xoay theo
    EXIF. Không phải ảnh / PDF, quá SO_ANH_TOI_DA trang → LoiPhieu; ảnh không phải JPEG quá DIEM_ANH_TOI_DA điểm ảnh → LoiPhieu 413."""
    from PIL import Image, ImageOps, UnidentifiedImageError
    if data[:5] == b'%PDF-':
        import pypdfium2 as pdfium
        try:
            with config.KHOA_PDFIUM:
                pdf = pdfium.PdfDocument(data)
                try:
                    if len(pdf) > MAX_PAGE_IMAGES:
                        raise ParcelSheetError(TOO_MANY_PAGES_MESSAGE, 'qua_nhieu_trang')
                    return [_pdf_page_image(pdf[index]) for index in range(len(pdf))]
                finally:
                    pdf.close()
        except ParcelSheetError:
            raise
        except Exception:  # noqa: BLE001 — PDF hỏng / có mật khẩu: pdfium ném lỗi riêng theo bản
            raise ParcelSheetError('Không mở được file PDF (hỏng hoặc có mật khẩu) — chụp lại phiếu thành ảnh.', 'anh_khong_hop_le', 415) from None
    try:
        img = Image.open(io.BytesIO(data), formats=IMAGE_FORMATS)
        if img.format in ('JPEG', 'MPO'):
            img.draft('RGB', (MAX_IMAGE_SIDE, MAX_IMAGE_SIDE))      # giải mã thu nhỏ 1/2 – 1/8: ảnh 200 MP không bung ra bộ nhớ
        elif img.width * img.height > MAX_IMAGE_PIXELS:
            raise ParcelSheetError('Ảnh quá lớn (quá nhiều điểm ảnh) — chụp lại ảnh JPG, hoặc thu nhỏ ảnh rồi chọn lại.', 'anh_qua_lon', 413)
        img.load()
        img = ImageOps.exif_transpose(img).convert('RGB')
        img.thumbnail((MAX_IMAGE_SIDE, MAX_IMAGE_SIDE))
        return [img]
    except ParcelSheetError:
        raise
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        raise ParcelSheetError('File không phải ảnh (JPG / PNG) hay PDF — chọn ảnh chụp phiếu.', 'anh_khong_hop_le', 415) from None


def _raw(value):
    """Chữ một ô như model / RapidOCR trả, bỏ khoảng trắng; số thực tròn (12.0 — model trả số thay chuỗi) → '12'."""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return re.sub(r'\s+', '', str(value if value is not None else ''))


def _tidy_number(value):
    """Chữ một ô Tờ / Thửa: bỏ khoảng trắng, dấu chấm / phẩy thừa ở hai đầu."""
    return _raw(value).strip('.,;:-_|')


def _make_row(page, stt, sheet, parcel, suspect=()):
    raw = {'to': _raw(sheet), 'thua': _raw(parcel)}
    sheet, parcel = _tidy_number(sheet), _tidy_number(parcel)
    suspect = {column for column in suspect if column in ('to', 'thua')}
    suspect |= {column for column, value in (('to', sheet), ('thua', parcel)) if not _VALID_NUMBER_RE.match(value)}
    # dấu bị bỏ ngoài dấu chấm / phẩy cuối ("-5", "|12", "12;"): chữ còn lại có thể không đúng ý người viết → tô cho người nhập soát
    suspect |= {column for column, value in (('to', sheet), ('thua', parcel)) if raw[column].rstrip('.,') != value}
    return {'trang': page, 'stt': stt, 'to': sheet, 'thua': parcel, 'nghi': sorted(suspect)}


def parse_llm_rows(text, page=1):
    """Trả lời của model → các dòng. Không phải mảng JSON đúng dạng → None (nơi gọi đọc lại bằng RapidOCR)."""
    body = re.sub(r'^```(?:json)?|```$', '', str(text or '').strip(), flags=re.M).strip()
    start, end = body.find('['), body.rfind(']')
    if start < 0 or end < start:
        return None
    try:
        items = json.loads(body[start:end + 1])
    except ValueError:
        return None
    if not isinstance(items, list) or not all(isinstance(item, dict) for item in items):
        return None
    out = []
    for item in items:
        sheet, parcel = item.get('to'), item.get('thua')
        if not all(value is None or isinstance(value, (str, int, float)) for value in (sheet, parcel)):
            return None
        if not _tidy_number(sheet) and not _tidy_number(parcel):
            continue
        stt = item.get('stt')
        stt = int(stt) if isinstance(stt, int) or (isinstance(stt, str) and stt.strip().isdigit()) else None
        suspect = item.get('khong_chac') or []
        out.append(_make_row(page, stt, sheet, parcel, suspect if isinstance(suspect, list) else []))
    return out


def parse_llm_row(text, page, stt):
    """Trả lời của model cho một dòng cắt (PROMPT_DONG) → dòng, hoặc None (sai dạng / model thấy cả hai ô trống)."""
    body = re.sub(r'^```(?:json)?|```$', '', str(text or '').strip(), flags=re.M).strip()
    start, end = body.find('{'), body.rfind('}')
    if start < 0 or end < start:
        return None
    try:
        item = json.loads(body[start:end + 1])
    except ValueError:
        return None
    if not isinstance(item, dict):
        return None
    sheet, parcel = item.get('to'), item.get('thua')
    if not all(value is None or isinstance(value, (str, int, float)) for value in (sheet, parcel)) \
            or (not _tidy_number(sheet) and not _tidy_number(parcel)):
        return None
    suspect = item.get('khong_chac') or []
    return _make_row(page, stt, sheet, parcel, suspect if isinstance(suspect, list) else [])


def has_llm():
    """Có nhà cung cấp model OCR (khóa API) không — không có thì doc_phieu không cắt ảnh gửi đi."""
    from ocr import llm_ocr
    return bool(llm_ocr.available_providers())


def _call_llm(image, prompt):
    """Một ảnh + câu lệnh → (chữ trả lời hoặc None, model có trả lời không). Trả lời False (không cấu hình, hết giờ, lỗi nhà cung cấp)
    thì doc_phieu không gọi model nữa trong lần đọc."""
    from ocr import llm_ocr
    if not llm_ocr.available_providers():
        return None, False
    with tempfile.TemporaryDirectory(prefix='gtdd_phieu_') as tmp_dir:
        image_path = Path(tmp_dir) / 'anh.jpg'
        image.save(image_path, format='JPEG', quality=90)
        try:
            text, _ = llm_ocr.transcribe(image_path, prompt=prompt, image_type='phieu_ke_thua')
        except Exception:  # noqa: BLE001 — lỗi lạ của lối gọi: giữ kết quả RapidOCR, không 500
            return None, False
    return (text, True) if text else (None, False)


def _crop_row(image, layout, stt):
    """Ảnh cắt một dòng (hai ô Tờ + Thửa, chừa mép) theo hình bảng RapidOCR tìm được; dòng thấp thì phóng 2 × cho model dễ đọc."""
    width, height = image.size
    row_y, row_height = layout['y'][stt], layout['cao']
    box = (max(0, int((layout['trai'] - 0.01) * width)), max(0, int((row_y - row_height * 0.7) * height)),
           min(width, int((layout['phai'] + 0.01) * width) + 1), min(height, int((row_y + row_height * 0.7) * height) + 1))
    cropped = image.crop(box)
    if cropped.height < 80:
        cropped = cropped.resize((cropped.width * 2, cropped.height * 2))
    return cropped


def _fold_text(text):
    import unicodedata
    text = unicodedata.normalize('NFD', str(text).replace('đ', 'd').replace('Đ', 'D'))
    return ' '.join(''.join(char for char in text if not unicodedata.combining(char)).lower().split())


_SHEET_RE = re.compile(r'(so )?t[o0]')                   # "Tờ" sau khi bỏ dấu; RapidOCR hay đọc "Tò", "Tô"
_PARCEL_RE = re.compile(r'(so )?th\w{0,3}')              # "Thửa": RapidOCR hay rơi chữ có dấu — "Thra", "Tha", "Thua"


def rows_from_boxes(boxes, page=1):
    """Các khung chữ RapidOCR của một trang ([chữ, x0, y0, x1, y1, điểm], tọa độ 0–1) → các dòng. Cột theo khung tiêu đề "Tờ" và
    "Thửa" cùng hàng với "STT" (hai cột rộng bằng nhau, liền nhau; thấy STT mà thiếu một trong hai thì suy theo bề rộng cột đã in —
    RONG_MM); dòng theo số STT in sẵn ở bên trái cột Tờ. Không thấy tiêu đề → []."""
    return read_boxes(boxes, page)[0]


def read_boxes(boxes, page=1):
    """Như dong_tu_khung, kèm hình bảng để cắt dòng gửi model: (các dòng, {trai, phai — mép cột Tờ / Thửa, y: {stt: tâm dòng}, cao}
    — tọa độ 0–1); không thấy bảng → ([], None). Chữ nằm giữa hai dòng (lệch tâm dòng 0,6–1 chiều cao dòng — viết tràn dòng) vào dòng
    gần nhất và đánh dấu ô đó không chắc; xa hơn thì bỏ như trước."""
    center = lambda box: ((box[1] + box[3]) / 2, (box[2] + box[4]) / 2)  # noqa: E731
    stt_box = next((box for box in boxes if _fold_text(box[0]) == 'stt'), None)
    same_row = (lambda box: abs(center(box)[1] - center(stt_box)[1]) < max(stt_box[4] - stt_box[2], 0.005)) \
        if stt_box else (lambda box: True)
    headers = {}
    for box in boxes:
        folded = _fold_text(box[0])
        if not same_row(box):
            continue
        if _SHEET_RE.fullmatch(folded) and 'to' not in headers:
            headers['to'] = box
        elif _PARCEL_RE.fullmatch(folded) and 'thua' not in headers:
            headers['thua'] = box
    centers_x = {column: center(box)[0] for column, box in headers.items()}
    if stt_box and len(centers_x) == 1:
        # tâm cột theo mm từ mép trái bảng: STT 7, Tờ 14 + 15, Thửa 14 + 30 + 15
        centers_mm = {'stt': COLUMN_WIDTHS_MM[0] / 2, 'to': COLUMN_WIDTHS_MM[0] + COLUMN_WIDTHS_MM[1] / 2, 'thua': COLUMN_WIDTHS_MM[0] + COLUMN_WIDTHS_MM[1] + COLUMN_WIDTHS_MM[2] / 2}
        (column, column_x), stt_x = next(iter(centers_x.items())), center(stt_box)[0]
        scale = (column_x - stt_x) / (centers_mm[column] - centers_mm['stt'])
        missing = 'thua' if column == 'to' else 'to'
        centers_x[missing] = stt_x + scale * (centers_mm[missing] - centers_mm['stt'])
    if len(centers_x) < 2:
        return [], None
    sheet_x, parcel_x = centers_x['to'], centers_x['thua']
    half = abs(parcel_x - sheet_x) / 2
    if half < 0.01:
        return [], None
    top = max([box[4] for box in headers.values()] + ([stt_box[4]] if stt_box else []))
    sheet_left, mid, parcel_right = sheet_x - half, (sheet_x + parcel_x) / 2, parcel_x + half
    marks = sorted((center(box)[1], int(box[0])) for box in boxes
                   if box[0].strip().isdigit() and center(box)[1] > top and center(box)[0] < sheet_left
                   and len(box[0].strip()) <= 3)
    if not marks:
        return [], None
    steps = sorted(next_mark[0] - mark[0] for mark, next_mark in zip(marks, marks[1:]))
    row_height = steps[len(steps) // 2] if steps else 0.04
    cells, offset = {}, set()
    for box in boxes:
        center_x, center_y = center(box)
        if center_y <= top or not sheet_left <= center_x <= parcel_right:
            continue
        nearest = min(marks, key=lambda mark: abs(mark[0] - center_y))
        if abs(nearest[0] - center_y) > row_height:
            continue
        column = 'to' if center_x < mid else 'thua'
        if abs(nearest[0] - center_y) > row_height * 0.6:
            offset.add((nearest[1], column))
        cells.setdefault((nearest[1], column), []).append((center_x, box[0], float(box[5])))
    out = []
    for _, stt in marks:
        sheet_items = sorted(cells.get((stt, 'to'), []))
        parcel_items = sorted(cells.get((stt, 'thua'), []))
        if not sheet_items and not parcel_items:
            continue
        suspect_cols = {column for column, items in (('to', sheet_items), ('thua', parcel_items))
                        if not items or min(score for _, _, score in items) < CONFIDENT_SCORE or (stt, column) in offset}
        out.append(_make_row(page, stt, ''.join(text for _, text, _ in sheet_items),
                             ''.join(text for _, text, _ in parcel_items), suspect_cols))
    layout = {'trai': sheet_left, 'phai': parcel_right,
              'y': {row_stt: mark_y for mark_y, row_stt in marks}, 'cao': row_height}
    return out, layout


def _read_rapidocr(image, page):
    from ocr import toa_do
    return read_boxes(toa_do.row_frames(image), page)


def _merge(rapid_rows, llm_rows):
    """Kết quả RapidOCR + kết quả model cả trang: dòng RapidOCR đọc chắc giữ nguyên; dòng không chắc lấy của model (cùng STT, model có
    đọc); dòng chỉ model thấy (RapidOCR không thấy chữ) thêm vào. Xếp theo STT."""
    by_stt = {row['stt']: row for row in llm_rows if row['stt'] is not None}
    out = [by_stt.get(row['stt'], row) if row['nghi'] else row for row in rapid_rows]
    rapid_stts = {row['stt'] for row in rapid_rows}
    out += [row for row in llm_rows if row['stt'] is None or row['stt'] not in rapid_stts]
    return sorted(out, key=lambda row: (row['stt'] is None, row['stt'] or 0))


def read_uploads(files):
    """Các tệp tải lên (đối tượng có .read) → list bytes, đọc tới TEP_TOI_DA + 1 byte cho CẢ lần (không phải mỗi tệp — máy chủ trung tâm
    nhận thân tới 300 MB) và tối đa SO_ANH_TOI_DA + 1 tệp; quá thì doc_phieu báo 413 / quá nhiều trang."""
    out, remaining = [], MAX_UPLOAD_BYTES + 1
    for upload in files[:MAX_PAGE_IMAGES + 1]:
        chunk = upload.read(remaining)
        out.append(chunk)
        remaining -= len(chunk)
        if remaining <= 0:
            break
    return out


def read_sheet(file_bytes, decoder=None):
    """Các tệp ảnh / PDF phiếu đã ghi (list bytes — một lần tải lên) → {dong: [{trang, stt, to, thua, nghi}], nguon: 'llm' | 'rapidocr' |
    'ca_hai', canh_bao: [câu], so_trang}; trang đánh số nối tiếp qua các tệp. Từng trang: RapidOCR trước, dòng không chắc (hay cả trang
    khi không chắc nhiều / RapidOCR không thấy gì) mới nhờ model OCR — xem đầu file. Chưa chọn tệp / quá lớn / quá SO_ANH_TOI_DA trang /
    không cách nào đọc được (máy không có RapidOCR và model không trả lời) → LoiPhieu. decoder: hàm thay anh_trang (máy chủ trung tâm giải mã
    PDF trong tiến trình con — trung_tam/giai_ma.anh_trang_phieu)."""
    if not file_bytes:
        raise ParcelSheetError('Chưa chọn ảnh phiếu.', 'du_lieu_sai')
    if sum(len(data) for data in file_bytes) > MAX_UPLOAD_BYTES:
        raise ParcelSheetError(f'Ảnh quá lớn (tối đa {MAX_UPLOAD_BYTES // 1024 ** 2} MB mỗi lần đọc).', 'anh_qua_lon', 413)
    images = []
    for data in file_bytes:
        images += (decoder or page_images)(data)
        if len(images) > MAX_PAGE_IMAGES:
            raise ParcelSheetError(TOO_MANY_PAGES_MESSAGE, 'qua_nhieu_trang')
    from ocr import toa_do
    has_rapid = toa_do.has_rapidocr()
    if not has_rapid and not has_llm():
        raise ParcelSheetError('Không đọc được phiếu: máy này chưa cài RapidOCR và model OCR chưa cấu hình — gõ tay Tờ / Thửa.')
    rows, sources = [], set()
    llm_state = {'available': has_llm(), 'calls': 0}          # model còn dùng được (một lần không trả lời → thôi cả lượt đọc), số lần đã gọi
    still_suspect = False                            # còn ô / trang cần model mà không nhờ được

    def ask(image, prompt):
        if not llm_state['available'] or llm_state['calls'] >= MAX_LLM_CALLS:
            return None
        llm_state['calls'] += 1
        text, answered = _call_llm(image, prompt)
        llm_state['available'] = llm_state['available'] and answered
        return text
    for page_number, image in enumerate(images, 1):
        result, layout, rapid_failed = [], None, False
        if has_rapid:
            try:
                result, layout = _read_rapidocr(image, page_number)
            except Exception:  # noqa: BLE001 — model RapidOCR lỗi: nhờ model OCR cả trang, không có thì báo câu
                if not llm_state['available']:
                    raise ParcelSheetError('Không đọc được phiếu bằng RapidOCR — thử lại, hoặc gõ tay Tờ / Thửa.') from None
                rapid_failed = True
            if result:
                sources.add('rapidocr')
        suspect = [row for row in result if row['nghi']]
        if result and not suspect:
            rows += result
            continue
        if result and len(suspect) <= MAX_CROPPED_ROWS and layout is not None:      # từng dòng không chắc: ảnh cắt hai ô Tờ + Thửa
            replacements = {}
            for row in suspect:
                text = ask(_crop_row(image, layout, row['stt']), ROW_PROMPT)
                replacement = parse_llm_row(text, page_number, row['stt']) if text else None
                if replacement is None:
                    still_suspect = True
                else:
                    replacements[row['stt']] = replacement
            if replacements:
                sources.add('llm')
            rows += [replacements.get(row['stt'], row) for row in result]
            continue
        text = ask(image, PROMPT)               # cả trang một lần: nhiều dòng không chắc, hay RapidOCR không thấy bảng / dòng nào
        llm_rows = parse_llm_rows(text, page_number) if text else None
        if llm_rows is None:
            # trang không có kết quả RapidOCR (chưa cài / lỗi) mà model không đọc được (không trả lời, chưa cấu hình, trả lời sai dạng):
            # báo lỗi — trả 0 dòng thì người dùng tưởng phiếu trắng (27/11/2026, góp ý rà soát #772)
            if not has_rapid or rapid_failed:
                raise ParcelSheetError('Không đọc được phiếu: model OCR không đọc được (không trả lời, chưa cấu hình hoặc trả lời sai dạng) và '
                               + ('RapidOCR lỗi' if rapid_failed else 'máy này chưa cài RapidOCR') + ' — gõ tay Tờ / Thửa.')
            still_suspect = still_suspect or bool(suspect)
            rows += result
            continue
        sources.add('llm')
        rows += _merge(result, llm_rows)
    warnings = []
    if still_suspect:
        warnings.append('Đọc bằng RapidOCR; các ô không chắc chưa nhờ được model OCR (chưa cấu hình hoặc không trả lời) — soát kỹ các ô tô '
                        'vàng với phiếu.')
    if not rows:
        warnings.append('Không thấy dòng nào có Tờ / Thửa — chụp lại thẳng, rõ, đủ cả bảng (cả dòng tiêu đề cột).')
    return {'dong': rows, 'nguon': 'ca_hai' if len(sources) > 1 else (sources.pop() if sources else 'rapidocr'), 'canh_bao': warnings,
            'so_trang': len(images)}
