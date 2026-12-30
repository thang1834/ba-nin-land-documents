"""
Điền ba mẫu đơn đăng ký đất đai (Word) — data/templates/word/, theo mẫu đơn Phụ lục 01. Dùng bởi trang Nhập đơn đăng ký
(ui/core/don_dang_ky.py) và Thông báo kết quả đăng ký.

Tách từ Bước 3 (scripts/3_generate_forms.py — tạo đơn Word hàng loạt từ sổ theo dõi) khi Bước 3 bị gỡ 16/11/2026 (người dùng: "Loại bỏ
bước 3 đi nhé vì nó không khả thi, chúng ta không biết được ai có sổ ai không, cứ tạo đơn thì rất là phức tạp. Chưa kể những người
trùng tên mà tạo nhầm thì thiệt hại rất lớn"): đơn chỉ còn làm từng người ở trang Nhập đơn.

- replace_placeholders / remaining_placeholders: thay ô {{…}} (kể cả ô bị Word chia nhiều run).
- set_longitude_send, longitude_send_default, locality_list_default: dòng "Kính gửi" và địa danh dòng ký theo địa bàn (config.ADDRESS_2_LEVEL).
- standard_row_date, number_date, number_month: dòng ngày tháng theo Nghị định 30/2020/NĐ-CP.
- create_land_table: bảng Danh sách các thửa đất của mẫu nhiều thửa (khối ký cuối bảng không kẻ khung — set_staff_cell).
- number_area / print_area / area_print: diện tích làm tròn một chữ số thập phân (hướng dẫn (6) của mẫu đơn).
"""

import copy
import re
import sys
import unicodedata
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from pathlib import Path

from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt, RGBColor

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402

PLACEHOLDER_RE = re.compile(r'\{\{[A-Z_]+\}\}')


def safe_filename(name):
    return re.sub(r'[\\/:*?"<>|]+', '_', name).strip().replace(' ', '_')


# ----------------------------------------------------------------------------
# Thay placeholder (xử lý cả placeholder bị Word chia thành nhiều run)
# ----------------------------------------------------------------------------
def _replace_in_paragraph(paragraph, data):
    if not any(key in paragraph.text for key in data):
        return
    # Thử thay trong từng run trước để giữ định dạng từng đoạn
    for run in paragraph.runs:
        for key, value in data.items():
            if key in run.text:
                run.text = run.text.replace(key, str(value))
    if not any(key in paragraph.text for key in data):
        return
    # Placeholder bị chia nhiều run: gom text về run đầu (giữ định dạng run đầu)
    full = paragraph.text
    for key, value in data.items():
        full = full.replace(key, str(value))
    runs = paragraph.runs
    runs[0].text = full
    for run in runs[1:]:
        run.text = ''


def replace_placeholders(read, data):
    """Replace placeholders trong document"""
    for paragraph in read.paragraphs:
        if '{{TABLE_DANH_SACH}}' in paragraph.text:
            continue
        _replace_in_paragraph(paragraph, data)
    for table in read.tables:
        for row in table.rows:
            for cell in row.cells:
                for paragraph in cell.paragraphs:
                    _replace_in_paragraph(paragraph, data)


def replace_segment(paragraph, text):
    """Thay chữ cả đoạn, giữ định dạng run đầu (như khi gom ô bị Word chia nhiều run)."""
    if paragraph.runs:
        paragraph.runs[0].text = text
        for run in paragraph.runs[1:]:
            run.text = ''
    else:
        paragraph.add_run(text)


def set_longitude_send(read, recipient):
    """Đoạn đầu tiên bắt đầu bằng "Kính gửi" (ba mẫu ghi cứng "Kính gửi: Ủy ban nhân dân phường Việt Yên") → "Kính gửi: <recipient>",
    nơi nhận in đậm (11/11/2026, người dùng xem bản in trang Nhập đơn) — run riêng chép định dạng run đầu rồi bật đậm."""
    for paragraph in read.paragraphs:
        if paragraph.text.strip().startswith('Kính gửi'):
            replace_segment(paragraph, 'Kính gửi: ')
            run = paragraph.add_run(recipient)
            if paragraph.runs[0]._r.rPr is not None:
                run._r.insert(0, copy.deepcopy(paragraph.runs[0]._r.rPr))
            run.bold = True
            return


def longitude_send_from(new_commune):
    """Xã mới của địa chỉ 2 cấp ('Xã Cẩm Lý') → 'Ủy ban nhân dân xã Cẩm Lý'; trống → ''. Máy chủ trung tâm gọi với xã mới của địa bàn
    trong CSDL (bản web, 16/11/2026)."""
    level, _, name = (new_commune or '').partition(' ')
    return f'Ủy ban nhân dân {level.lower()} {name}' if name else ''


def longitude_send_default():
    """Chữ sau "Kính gửi:" theo địa bàn: config.ADDRESS_2_LEVEL có xã mới ('Xã Cẩm Lý') → 'Ủy ban nhân dân xã Cẩm Lý'; địa bàn không cấu
    hình (Việt Yên) → '' — giữ chữ sẵn trong mẫu."""
    return longitude_send_from((config.two_level_address() or {}).get('xa_moi'))


def locality_list_default():
    """Địa danh dòng ký ("Cẩm Lý, ngày … tháng … năm …"): tên có dấu của xã / phường đang làm (config.accented_name); chưa chọn địa bàn →
    config.LOCALITY_REGISTRY."""
    return config.accented_name(config.LOCALITY)[1] if config.LOCALITY else config.LOCALITY_REGISTRY


def remaining_placeholders(read):
    found = set()
    for paragraph in read.paragraphs:
        found |= set(PLACEHOLDER_RE.findall(paragraph.text))
    for table in read.tables:
        for row in table.rows:
            for cell in row.cells:
                for paragraph in cell.paragraphs:
                    found |= set(PLACEHOLDER_RE.findall(paragraph.text))
    return found


# Thụt trái của khối ký cuối bảng Danh sách các thửa đất: bảng rộng ~160 mm (bản in A4) / 166 mm (Word) → khối còn ~84–90 mm bên phải,
# đủ cho dòng dài nhất ("<địa danh>, ngày … tháng … năm …" ≈ 60–79 mm cỡ 11) không xuống dòng.
BLOCK_SIGN_THUT_MM = 72
BLOCK_SIGN_WAY_PT = 12            # khoảng cách từ dòng thửa cuối tới khối ký: một dòng chữ
_ROW_DATE = re.compile(r'^[^\n]+, ngày [^\n]+ tháng [^\n]+ năm ')


def standard_row_date(read):
    """Dòng "<địa danh>, ngày … tháng … năm …" của khối ký trên trang đơn (ô bảng ký cuối trang; mẫu Word để địa danh nghiêng, chữ
    "ngày / tháng / năm" đứng, số in đậm): đưa về thể thức văn bản hành chính (Nghị định 30/2020/NĐ-CP, Phụ lục I — địa danh và thời
    gian: chữ in thường, kiểu nghiêng) — cả dòng nghiêng, không đậm, giống dòng ngày của khối ký cuối bảng Danh sách các thửa đất
    (người dùng 11/11/2026: "format chuẩn giấy tờ hành chính nhà nước nhé"). Chỉ đổi các run của dòng đầu đoạn (tới chỗ xuống dòng);
    "Người kê khai" đậm và hai dòng chú thích nghiêng giữ nguyên. Trả số đoạn đã sửa."""
    fixed = 0
    for table in read.tables:
        for cell in (c for row in table.rows for c in row.cells):
            for paragraph in cell.paragraphs:
                if not _ROW_DATE.match(paragraph.text):
                    continue
                for run in paragraph.runs:
                    if '\n' in run.text:
                        break
                    run.italic, run.bold = True, None
                fixed += 1
    return fixed


def set_staff_cell(cell, edges=('left', 'bottom', 'right')):
    """Tắt viền các cạnh `edges` của một ô bảng (w:tcBorders … val="nil", đè viền của kiểu Table Grid). Dùng cho dòng ký cuối bảng Danh sách
    các thửa đất: giữ cạnh trên (là đường kẻ dưới của dòng thửa cuối), bỏ trái / dưới / phải để khối ký nằm ngoài khung bảng."""
    cell_props = cell._tc.get_or_add_tcPr()
    borders = cell_props.find(qn('w:tcBorders'))
    if borders is None:
        borders = OxmlElement('w:tcBorders')
        cell_props.insert_element_before(borders, 'w:shd', 'w:noWrap', 'w:tcMar', 'w:textDirection', 'w:tcFitText', 'w:vAlign', 'w:hideMark',
                                    'w:headers', 'w:cellIns', 'w:cellDel', 'w:cellMerge', 'w:tcPrChange')
    for edge in ('top', 'left', 'bottom', 'right'):               # đúng thứ tự phần tử con của tcBorders
        if edge in edges:
            border_el = borders.find(qn(f'w:{edge}'))
            if border_el is None:
                border_el = OxmlElement(f'w:{edge}')
                borders.append(border_el)
            border_el.set(qn('w:val'), 'nil')


def number_date(n):
    """Số chỉ ngày trên dòng ký theo Nghị định 30/2020/NĐ-CP (Phụ lục I): ngày nhỏ hơn 10 ghi thêm số 0 ("ngày 05")."""
    return f'{int(n):02d}'


def number_month(n):
    """Số chỉ tháng theo Nghị định 30/2020/NĐ-CP: tháng 1, 2 ghi thêm số 0 ("tháng 01", "tháng 02"), các tháng khác giữ nguyên ("tháng 3")
    — tránh sửa thành tháng 11, 12 (14/11/2026, học từ CamScan_v2)."""
    n = int(n)
    return f'{n:02d}' if n < 3 else str(n)


def create_land_table(read, land_list, day, month, year, place=None, address_color=RGBColor(255, 0, 0)):
    """Tạo bảng danh sách thửa đất cho template nhiều thửa. place: địa danh dòng ký cuối bảng (mặc định theo địa bàn — locality_list_default);
    address_color: màu chữ cột Địa chỉ (Bước 3 tô đỏ; None = màu chữ thường — trang Nhập đơn đăng ký in cho người dân ký)."""
    table_placeholder = None
    for para in read.paragraphs:
        if '{{TABLE_DANH_SACH}}' in para.text:
            table_placeholder = para
            break
    if not table_placeholder:
        return

    table_placeholder.clear()

    total_rows = 2 + len(land_list) + 1
    table = read.add_table(rows=total_rows, cols=8)
    table.style = 'Table Grid'

    cells = table.rows[0].cells
    cells[0].text = 'Số\nthứ\ntự'
    cells[1].text = 'Thửa\nđất số\n(nếu có)'
    cells[2].text = 'Tờ bản\nđồ số\n(nếu có)'
    cells[3].text = 'Địa chỉ thửa đất'
    cells[4].text = 'Diện tích\n(m²)'
    cells[5].text = 'Sử\ndụng\nvào\nmục\nđích'
    cells[6].text = 'Thời hạn\nđề nghị được sử\ndụng đất'
    cells[7].text = 'Nguồn gốc sử\ndụng đất'
    for cell in cells:
        cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        for run in cell.paragraphs[0].runs:
            run.bold = True
            run.font.size = Pt(11)

    cells = table.rows[1].cells
    for i in range(8):
        cells[i].text = f'({i+1})'
        cells[i].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        for run in cells[i].paragraphs[0].runs:
            run.italic = True
            run.font.size = Pt(10)

    for idx, land in enumerate(land_list):
        cells = table.rows[2 + idx].cells
        cells[0].text = str(idx + 1)
        cells[0].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        cells[1].text = str(land['so_thua'])
        cells[1].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        cells[2].text = str(land['so_to'])
        cells[2].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        # Địa chỉ - màu đỏ (address_color)
        p = cells[3].paragraphs[0]
        p.clear()
        run = p.add_run(str(land['dia_chi']))
        if address_color is not None:
            run.font.color.rgb = address_color
        cells[4].text = str(land['dien_tich'])
        cells[4].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        cells[5].text = str(land['loai_dat'])
        cells[5].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        cells[6].text = land.get('thoi_han', '')
        cells[6].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        cells[7].text = land.get('nguon_goc', '')

    for row in table.rows[:-1]:     # tiêu đề, dòng (1)…(8) và các dòng thửa: chữ giữa ô theo chiều dọc (người dùng 11/11/2026: "align center đi")
        for cell in row.cells:
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER

    footer_row = table.rows[-1]
    merged_cell = footer_row.cells[0].merge(footer_row.cells[-1])
    set_staff_cell(merged_cell)          # khối ký không kẻ khung (người dùng 11/11/2026: "phần này k có border nhé")
    paragraph = merged_cell.paragraphs[0]
    # Khối ký nằm nửa phải trang, bốn dòng thẳng tâm với nhau như khối ký ở trang đơn (người dùng 11/11/2026: "center người kê khai đi"
    # — trước là canh phải, dòng dài dòng ngắn lệch nhau): canh giữa + thụt trái BLOCK_SIGN_THUT_MM.
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.paragraph_format.left_indent = Mm(BLOCK_SIGN_THUT_MM)
    paragraph.paragraph_format.space_before = Pt(BLOCK_SIGN_WAY_PT)       # cách bảng một dòng (người dùng 11/11/2026: "hơi sát vs table")
    # dòng địa danh, ngày tháng năm: in nghiêng cả dòng, không đậm — thể thức văn bản hành chính (Nghị định 30/2020/NĐ-CP, Phụ lục I)
    paragraph.add_run(f'{place or locality_list_default()}, ngày {number_date(day)} tháng {number_month(month)} năm {year}').italic = True
    paragraph.add_run('\n')
    run = paragraph.add_run('Người kê khai')
    run.bold = True
    paragraph.add_run('\n')
    paragraph.add_run('(Người sử dụng đất/Người quản lý đất)').italic = True
    paragraph.add_run('\n')
    paragraph.add_run('(Ký và ghi rõ họ tên)').italic = True


def number_area(value):
    """Chữ diện tích ("1436,3", "1436.3", "1.436,3", "300") → Decimal; không phải số / trống → None."""
    text = unicodedata.normalize('NFC', str(value if value is not None else '')).strip().replace(' ', '')
    if not text:
        return None
    if text.count('.') > 1 or (',' in text and '.' in text and text.find('.') < text.find(',')):
        text = text.replace('.', '')                         # dấu chấm phân nghìn
    try:
        number = Decimal(text.replace(',', '.'))
    except InvalidOperation:
        return None
    return number if number.is_finite() else None


def print_area(number):
    """Decimal → chữ diện tích trên đơn: làm tròn MỘT chữ số thập phân, dấu phẩy ('300,0') — hướng dẫn (6) của mẫu đơn PL01."""
    return f'{number.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP):f}'.replace('.', ',')


def area_print(value):
    """Ô diện tích → chữ in: số → print_area; chữ khác giữ nguyên."""
    number = number_area(value)
    return print_area(number) if number is not None else unicodedata.normalize('NFC', str(value if value is not None else '')).strip()
