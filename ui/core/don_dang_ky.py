"""
Trang Nhập đơn đăng ký, phần thuần (máy chủ giao diện: ui/api/routers/nhap_don.py) — 10/11/2026, người dùng yêu cầu: nhập nhanh thông tin và in đơn luôn cho người
dân khỏi viết tay. Người vận hành gõ thông tin người kê khai và thửa đất; create_form điền vào một trong ba mẫu Word có sẵn
(data/templates/word/ — cùng mẫu Bước 3; ô {{…}} thay bằng hàm của scripts/don_word.py), form_html dựng HTML từ chính file Word
đã điền để xem trước và in từ trình duyệt (khổ A4, lề theo mẫu; @page lề 0 nên trình duyệt không in đầu / chân trang, lề là padding
của tờ, lặp ở mỗi trang giấy nhờ box-decoration-break). Ô bỏ trống in thành dòng chấm để người dân viết tay (như Bước 3). Dòng "Kính gửi" của mẫu
ghi cứng "phường Việt Yên" → thay theo địa bàn đang chọn ở thanh bên (cùng hàm với Bước 3), địa danh dòng ký cũng theo địa bàn, ngày
làm đơn là hôm nay (trang không có ô cho ba thứ này); ba dòng giấy tờ nộp kèm (1)–(3) thay theo ô nhập.

CCCD + chữ ký từ điện thoại (10/11/2026, người dùng: "chụp CCCD 2 mặt … in cả đơn, cả 2 mặt cccd … gói lại thành 1 pdf gom đơn và cccd",
ký tay trên màn hình điện thoại; ảnh do máy chủ tiếp nhận nhận — scripts/may_chu/don.py, cccd.py):
  - create_form(..., chu_ky=PNG): ảnh chữ ký + HỌ TÊN in hoa dưới dòng "(Ký, ghi rõ họ tên…)" của khối ký (mẫu nhiều thửa: cả khối ký cuối
    trang Danh sách các thửa đất); bỏ tối đa 3 dòng trống ở đầu đơn (trên mục 1) để khối ký thêm chỗ mà đơn một thửa vẫn vừa một trang.
  - create_form(..., anh_cccd=(mặt trước, mặt sau)): thêm một trang cuối, hai mặt thẻ đúng cỡ thật 85,6 × 54 mm (như bản photo).
  - form_html vẽ cả ảnh trong file Word (chữ ký, mặt thẻ) để xem trước / in.
  - pdf_from_html: in HTML ra PDF bằng Edge / Chrome không giao diện (giống hệt bản in từ trình duyệt; LibreOffice dựng mẫu đất ở thành 2
    trang); split_pdf: trang đơn / trang CCCD. save_dossier: ghi "<Mã> - GCN.pdf" (đơn đã ký) + "<Mã> - GT.pdf" (CCCD) vào
    dau_vao/bieu_mau_da_ky/<thôn>/<Mã>/ — hồ sơ đơn ĐKĐĐ chưa có GCN, đúng thư mục Bước 4 chế độ OCR đơn ĐKĐĐ (--loai ddk) đọc —
    chỗ duy nhất trang ghi vào dữ liệu.
"""

import base64
import html
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.enum.section import WD_ORIENT
from docx.shared import Emu, Mm, Pt
from docx.opc.exceptions import PackageNotFoundError
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

from core import paths  # noqa: F401  (đưa scripts/ vào sys.path)
import loi_rust_tep
from ocr import validate

config = paths.config
VN_TIMEZONE = timezone(timedelta(hours=7))   # ngày in trên đơn theo giờ Việt Nam, không theo múi giờ máy chủ (hosted UTC lệch 00–07h — Kiểm tổng #761/#763)


def today():
    return datetime.now(VN_TIMEZONE).date()

# mã mẫu → (nhãn trên trang, khóa đường dẫn mẫu Word trong config)
FORM_TYPES = {'dat_o': ('Đất ở', 'WORD_RESIDENTIAL_LAND'), 'nn1': ('Nông nghiệp 1 thửa', 'WORD_NN_1_PARCEL'),
       'nnN': ('Nông nghiệp nhiều thửa', 'WORD_NN_MANY_PARCELS')}
BLANK_LONG = '…' * 24              # ô bỏ trống → dòng chấm cho người dân viết tay (như Bước 3)
BLANK_SHORT = '…' * 8              # ô ngắn: số thửa, tờ, thời hạn, địa danh, tổng số thửa
# Mỗi dòng có ô trống phải vừa MỘT dòng trên bản xem trước / bản in (người dùng 11/11/2026, dòng Điện thoại … Hộp thư: "thu gọn 1 line
# thôi" — hai ô BLANK_LONG tràn sang dòng hai). Bản in dựng khổ A4: vùng chữ 210 mm − lề trái 30 − lề phải 20,1 = 453 pt (mẫu Word rộng
# 215,9 mm nên trong Word là 470 pt), cỡ 11. Máy không có Cambria (Mac) trình duyệt thay bằng Times New Roman: dấu … đậm rộng 11 pt
# (Cambria 8,5 pt) — đo bằng Times thì bốn dòng tràn khi để trống: b) số CCCD 460 pt, d) Điện thoại + Hộp thư, c) Diện tích (ô diện tích
# in hai lần) 463 pt, d) mục đích + thời điểm của mẫu đất ở 467 pt. Độ dài dưới đây đưa cả bốn về ≤ 441 pt
# (test_dong_co_o_trong_vua_mot_dong đo lại bằng phông thật).
BLANK_ID_CARD = '…' * 20             # số CCCD (dòng có nhãn dài "Giấy tờ nhân thân/pháp nhân (3): CCCD")
BLANK_PHONE = '…' * 8
BLANK_EMAIL = '…' * 9             # dài hơn ô điện thoại một chút: hộp thư viết tay cần chỗ hơn
BLANK_NARROW = '…' * 6               # diện tích (hai ô một dòng), mã loại đất, thời điểm sử dụng
BLANK_SHARED = '…' * 3             # diện tích sử dụng chung (PL01, 16/11/2026): dòng Diện tích có ba ô — ngắn để vẫn vừa một dòng
# Dòng "a) Họ và tên (2): {{HO_TEN}}, năm sinh: {{NAM_SINH}}." của ba mẫu theo PL01 (16/11/2026): để trống cả hai ô vẫn vừa một dòng
BLANK_NAME = '…' * 16
BLANK_BIRTH_YEAR = '…' * 6
DOTTED_LINE = '.' * 136           # dòng giấy tờ nộp kèm bỏ trống — như dòng (2), (3) của mẫu
# Gợi ý ô Thời hạn đề nghị theo hướng dẫn (8) của mẫu đơn — Phụ lục 01 (16/11/2026): "đến ngày …/…/…", "Lâu dài" hoặc "-/-" khi không
# xác định được thời hạn. Gõ ngày (15/10/2043) → đơn in "đến ngày 15/10/2043" (_term_text); chữ khác giữ nguyên. "50 năm" (27/11/2026, người
# dùng thêm — đất nông nghiệp giao có thời hạn) in nguyên chữ.
TERM_OPTIONS = ('Lâu dài', '50 năm', '-/-')
# gợi ý ô Nguồn gốc: danh sách chọn Nguồn gốc của báo cáo BIEU 01 (gõ được chữ khác) + "-/-" (27/11/2026, người dùng thêm — không xác định
# được nguồn gốc; chỉ là gợi ý của trang, không vào danh sách kiểm của BIEU 01)
ORIGIN_OPTIONS = (*validate.ORIGIN_LIST, '-/-')
MIME_DOCX = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'


def _word_form_module():
    """Module scripts/don_word.py (tách từ Bước 3 khi gỡ Bước 3, 16/11/2026): replace_placeholders, create_land_table, remaining_placeholders, safe_filename, Kính gửi /
    địa danh theo địa bàn (default_addressee, default_place, set_longitude_send, replace_segment)."""
    import don_word
    return don_word


def form_label(form_kind):
    return FORM_TYPES[form_kind][0]


def _compact(value):
    """Ô nhập → chuỗi NFC gộp khoảng trắng; None / NaN (ô trống của bảng) → ''."""
    if value is None or (isinstance(value, float) and value != value):
        return ''
    return ' '.join(config.nfc(str(value)).split())


def _or_blank(value, blank=BLANK_LONG):
    return _compact(value) or blank


def _land_code(value):
    """Mã loại đất gõ tay viết thường ('ont') → chữ hoa; mã ghép bỏ khoảng trắng quanh dấu + như GCN ('odt + cln' → 'ODT+CLN');
    chữ khác ('Đất ở + vườn') giữ nguyên."""
    text = _compact(value)
    parts = [part.strip() for part in text.split('+')]
    return '+'.join(parts).upper() if all(re.fullmatch(r'[A-Za-z]{2,4}', part) for part in parts) else text


def _start_date_text(value):
    """Ô Sử dụng từ thời điểm: chữ (năm '1993', gõ tự do) giữ nguyên; ngày chọn trên lịch (date) → '15/10/1993'."""
    return value.strftime('%d/%m/%Y') if isinstance(value, date) else value


def _parse_area(value):
    """Chữ diện tích → Decimal / None — cùng cách đọc với Bước 3 (don_word.number_area)."""
    return _word_form_module().number_area(_compact(value))


def _format_area(area):
    """Decimal → chữ diện tích một chữ số thập phân, dấu phẩy ('300,0') — hướng dẫn (6) của mẫu đơn PL01 (don_word.print_area)."""
    return _word_form_module().print_area(area)


def _area_text(value):
    """Ô diện tích → chữ in: số → _format_area; chữ khác giữ nguyên; trống → ''."""
    area = _parse_area(value)
    return _format_area(area) if area is not None else _compact(value)


def _shared_private_areas(total, shared):
    """(chữ diện tích sử dụng chung, sử dụng riêng) của dòng "c) Diện tích" (16/11/2026, PL01). Ô Sử dụng chung trống → chung để dòng
    chấm, riêng = cả thửa (như trước); có số → riêng = tổng − chung; không tính được (thiếu tổng, chữ, chung lớn hơn tổng) → riêng chấm."""
    total_area, shared_area = _parse_area(total), _parse_area(shared)
    if not _compact(shared):
        return BLANK_SHARED, (_format_area(total_area) if total_area is not None else _compact(total)) or BLANK_NARROW
    if total_area is None or shared_area is None or shared_area > total_area:
        return _area_text(shared) or BLANK_SHARED, BLANK_NARROW
    return _format_area(shared_area), _format_area(total_area - shared_area)


_TERM_DATE_RE = re.compile(r'(?:đến\s+ngày\s*)?(\d{1,2})\s*[/.-]\s*(\d{1,2})\s*[/.-]\s*(\d{4})', re.I)


def _term_text(value):
    """Ô Thời hạn đề nghị → chữ in theo hướng dẫn (8) của PL01: một ngày ("15/10/2043", "đến ngày 15/10/2043") → "đến ngày 15/10/2043";
    "Lâu dài", "-/-", chữ khác giữ nguyên."""
    text = _compact(value)
    match = _TERM_DATE_RE.fullmatch(text)
    return f'đến ngày {int(match.group(1)):02d}/{int(match.group(2)):02d}/{match.group(3)}' if match else text


def _birth_year(value):
    """Ô Năm sinh: ngày sinh đủ (dd/mm/yyyy của mã QR thẻ) → năm; chữ khác giữ nguyên."""
    text = _compact(value)
    match = re.fullmatch(r'\d{1,2}[/.-]\d{1,2}[/.-](\d{4})', text)
    return match.group(1) if match else text


def _printed_name(form_data):
    """Họ tên trên Thông báo kết quả theo hướng dẫn (2) của PL01: chữ in hoa + năm sinh ("NGUYỄN VĂN A, năm sinh: 1970"); không có năm
    sinh → chỉ họ tên. (Đơn: mẫu Word có sẵn "năm sinh: {{NAM_SINH}}".)"""
    birth_year = _birth_year(form_data.get('nam_sinh'))
    name = _or_blank(form_data.get('ho_ten')).upper()
    return f'{name}, năm sinh: {birth_year}' if birth_year else name


def default_addressee(new_locality=None):
    """Chữ sau "Kính gửi:" của đơn — như Bước 3 (don_word.longitude_send_default): config.ADDRESS_2_LEVEL có xã mới ('Xã Cẩm Lý') → 'Ủy ban
    nhân dân xã Cẩm Lý'; không có → chữ sẵn trong mẫu đất ở ('Ủy ban nhân dân phường Việt Yên'); mẫu không đọc được → ''.
    new_locality (chuỗi, kể cả ''): xã mới của địa bàn truyền thẳng thay cho địa bàn đang chọn — máy chủ trung tâm (bản web)."""
    addressee = _word_form_module().longitude_send_default() if new_locality is None else _word_form_module().longitude_send_from(new_locality)
    if addressee:
        return addressee
    try:
        for paragraph in Document(config.WORD_RESIDENTIAL_LAND).paragraphs:
            if paragraph.text.strip().startswith('Kính gửi'):
                return paragraph.text.split(':', 1)[-1].strip()
    except Exception:  # noqa: BLE001 — mẫu thiếu / hỏng: create_form báo lỗi rõ khi điền
        pass
    return ''


def default_place():
    """Địa danh dòng ký của đơn — như Bước 3 (don_word.locality_list_default): tên có dấu của xã / phường đang làm."""
    return _word_form_module().locality_list_default()


def land_types(form_kind):
    """[(mã, tên)] cho ô Mục đích sử dụng theo thứ tự của data/templates/reference/land-classification-codes.json: mẫu nông nghiệp →
    mọi mã nhóm đất nông nghiệp (NNP); mẫu đất ở → ONT, ODT (mẫu in "Đất ở (<mã>)") rồi các mã NNP — ô chọn được nhiều mã, đất ở +
    vườn in "Đất ở (ODT+CLN)" (10/11/2026, người dùng yêu cầu). File thiếu / hỏng → [] (ô vẫn gõ tay được mã)."""
    try:
        tree = json.loads(Path(config.LAND_CODES_JSON).read_text(encoding='utf-8'))['landClassificationCodes']['A']['categories']
    except (OSError, ValueError, KeyError, TypeError):
        return []

    def group_types(group_code):
        found = []

        def walk(node):
            if isinstance(node, dict):
                if isinstance(node.get('code'), str) and isinstance(node.get('name'), str):
                    found.append((node['code'], node['name']))
                for child in (node.get('subitems') or {}).values():
                    walk(child)

        for category in tree.values() if isinstance(tree, dict) else []:
            if isinstance(category, dict) and category.get('code') == group_code:
                for child in (category.get('items') or {}).values():
                    walk(child)
        return found

    agricultural = group_types('NNP')
    return [*((code, name) for code, name in group_types('PNN') if code in validate.RESIDENTIAL_LAND), *agricultural] if form_kind == 'dat_o' else agricultural


def default_land_type(form_kind, new_locality=None):
    """Mã chọn sẵn ở ô Mục đích sử dụng: mẫu đất ở theo cấp của xã mới trong config.ADDRESS_2_LEVEL (xã → ONT, phường → ODT); còn lại
    None (người nhập chọn). new_locality (chuỗi): xã mới truyền thẳng thay cho địa bàn đang chọn — máy chủ trung tâm (bản web)."""
    if form_kind != 'dat_o':
        return None
    if new_locality is None:
        new_locality = (config.two_level_address() or {}).get('xa_moi')
    level = (new_locality or '').split(' ')[0].lower()
    return {'xã': 'ONT', 'phường': 'ODT'}.get(level)


PREFILLED_FIELDS = ('dia_chi', 'thoi_han', 'nguon_goc')


def entered_parcels(form_data):
    """Các dòng của bảng thửa (mẫu nhiều thửa) đã nhập: có ít nhất một ô có chữ NGOÀI các ô trang điền sẵn cho mọi dòng (PREFILLED_FIELDS) —
    địa chỉ thôn đang chọn (11/11/2026, người dùng: "sao cột địa chỉ vẫn chưa tự fill vào vậy"), thời hạn + nguồn gốc mặc định (20/11/2026,
    người dùng: "bên nhiều thửa chưa điền sẵn thời hạn…"). Dòng chỉ có các ô đó là dòng chưa nhập — không vào đơn, không tính vào tổng
    số thửa."""
    return [parcel for parcel in (form_data.get('cac_thua') or []) if any(_compact(value) for field, value in parcel.items() if field not in PREFILLED_FIELDS)]


def _set_documents(doc, documents):
    """Các dòng (1), (2), (3) ngay dưới "3. Những giấy tờ nộp kèm theo": ô có chữ → "(i) <chữ>", ô trống → "(i)" + dòng chấm."""
    replace_paragraph = _word_form_module().replace_segment
    paragraphs = doc.paragraphs
    start = next((index for index, paragraph in enumerate(paragraphs) if paragraph.text.strip().startswith('3. Những giấy tờ')), None)
    if start is None:
        return
    for paragraph in paragraphs[start + 1:]:
        match = re.match(r'\s*\((\d)\)', paragraph.text)
        if not match:
            break
        number = int(match.group(1))
        text = _compact(documents[number - 1]) if number <= len(documents) else ''
        replace_paragraph(paragraph, f'({number}) {text}' if text else f'({number}){DOTTED_LINE}')


def _rust_defaults(form_data):
    """Tham số (Kính gửi, địa danh, hôm nay) cho bản Rust: hai giá trị theo địa bàn chỉ lấy khi ô trống, như bản Python."""
    return '' if form_data.get('kinh_gui') else default_addressee(), '' if form_data.get('dia_danh') else default_place(), today()


def _rust_fields(form_data):
    return {field: value for field, value in form_data.items() if field not in ('chu_ky', 'anh_cccd')}


def _rust_form(module, form_kind, form_data):
    template = Path(getattr(config, FORM_TYPES[form_kind][1]))
    return module.don_tao(template.read_bytes(), template.name, form_kind, _rust_fields(form_data), *_rust_defaults(form_data), form_data.get('chu_ky') or None,
                     [image for image in (form_data.get('anh_cccd') or ()) if image]) if template.is_file() else None


def _rust_notice(module, form_kind, form_data, notice_fields=None):
    return module.tb_tao(form_kind, _rust_fields(form_data), notice_fields or {}, *_rust_defaults(form_data))


@loi_rust_tep.choose(_rust_form)
def create_form(form_kind, form_data):
    """Điền mẫu `form_kind` ('residential_land' / 'nn1' / 'nnN') bằng các ô nhập `form_data` → Document. form_data: ho_ten, nam_sinh (ô {{NAM_SINH}} của mẫu — PL01 (2)),
    cccd, dia_chi, dien_thoai, email, giay_to
    (chữ dòng (1), (2), (3)); kinh_gui, dia_danh, ngay (date) thiếu → theo địa bàn (default_addressee, default_place) và hôm nay —
    trang không có ô cho ba thứ này, test truyền giá trị cố định; mẫu một thửa thêm thua, to, dia_chi_thua, dien_tich, loai_dat (mã,
    mã ghép 'ODT+CLN' hay chữ gõ tay), dt_chung (diện tích sử dụng chung — riêng = tổng − chung), thoi_diem (chữ — năm — hoặc date → dd/mm/yyyy), thoi_han, nguon_goc; mẫu nhiều thửa thêm
    cac_thua [{thua, to, dia_chi, dien_tich, loai_dat, thoi_han, nguon_goc}]. chung_quyen (mọi mẫu, 27/11/2026): None = không chung quyền
    (đơn như cũ); danh sách (kể cả rỗng) [{ho_ten, nam_sinh, loai_giay_to, so_giay_to, ngay_cap, noi_cap, dia_chi}] → thêm trang Mẫu số 15a
    đã điền (khổ ngang) sau đơn, trước trang CCCD (_add_co_ownership_page).
    Họ tên in hoa như Bước 3; ô trống → dòng chấm (cả hộp thư điện tử — người dùng 10/11/2026: "phần hộp thư thiếu ....", Bước 3 để trống; ô bảng nhiều thửa để trống). Thiếu mẫu, hay mẫu
    còn ô {{…}} không có trong danh sách (mẫu bị sửa thêm ô) → ValueError."""
    word_forms = _word_form_module()
    template = Path(getattr(config, FORM_TYPES[form_kind][1]))
    if not template.is_file():
        raise ValueError(f'Thiếu mẫu Word "{template.name}" trong data/templates/word/')
    doc = Document(template)
    form_date = form_data.get('ngay') or today()
    place = _or_blank(form_data.get('dia_danh') or default_place(), BLANK_SHORT)
    data = {'{{HO_TEN}}': _or_blank(form_data.get('ho_ten'), BLANK_NAME).upper(), '{{NAM_SINH}}': _birth_year(form_data.get('nam_sinh')) or BLANK_BIRTH_YEAR, '{{SO_CCCD}}': _or_blank(form_data.get('cccd'), BLANK_ID_CARD), '{{DIA_CHI_CHU}}': _or_blank(form_data.get('dia_chi')),
            '{{DIEN_THOAI}}': _or_blank(form_data.get('dien_thoai'), BLANK_PHONE), '{{EMAIL}}': _or_blank(form_data.get('email'), BLANK_EMAIL), '{{DIA_DANH}}': place,
            '{{NGAY}}': word_forms.number_date(form_date.day), '{{THANG}}': word_forms.number_month(form_date.month), '{{NAM}}': str(form_date.year)}
    parcels = entered_parcels(form_data) if form_kind == 'nnN' else []
    if form_kind == 'nnN':
        data['{{SO_LUONG_THUA}}'] = str(len(parcels)) if parcels else BLANK_SHORT
    else:
        shared, private = _shared_private_areas(form_data.get('dien_tich'), form_data.get('dt_chung'))
        data.update({'{{SO_THUA}}': _or_blank(form_data.get('thua'), BLANK_SHORT), '{{SO_TO}}': _or_blank(form_data.get('to'), BLANK_SHORT),
                     '{{DIA_CHI_THUA}}': _or_blank(form_data.get('dia_chi_thua')), '{{DIEN_TICH}}': _area_text(form_data.get('dien_tich')) or BLANK_NARROW,
                     '{{DT_CHUNG}}': shared, '{{DT_RIENG}}': private, '{{DT_QUAN_LY}}': BLANK_NARROW,
                     '{{LOAI_DAT}}': _land_code(form_data.get('loai_dat')) or BLANK_NARROW,
                     '{{THOI_DIEM}}': _or_blank(_start_date_text(form_data.get('thoi_diem')), BLANK_NARROW),
                     '{{THOI_HAN}}': _term_text(form_data.get('thoi_han')) or BLANK_SHORT, '{{NGUON_GOC}}': _or_blank(form_data.get('nguon_goc'))})
    if form_data.get('chu_ky'):
        _drop_blank_paragraphs(doc)
    word_forms.set_longitude_send(doc, _or_blank(form_data.get('kinh_gui') or default_addressee()))
    _set_documents(doc, list(form_data.get('giay_to') or []))
    word_forms.replace_placeholders(doc, data)
    word_forms.standard_row_date(doc)                # dòng địa danh, ngày tháng năm của khối ký: nghiêng cả dòng, không đậm (thể thức văn bản hành chính)
    if form_kind == 'nnN':
        word_forms.create_land_table(doc, [{'so_thua': _compact(parcel.get('thua')), 'so_to': _compact(parcel.get('to')), 'dia_chi': _compact(parcel.get('dia_chi')),
                                    'dien_tich': _area_text(parcel.get('dien_tich')), 'loai_dat': _land_code(parcel.get('loai_dat')),
                                    'thoi_han': _term_text(parcel.get('thoi_han')), 'nguon_goc': _compact(parcel.get('nguon_goc'))} for parcel in parcels],
                             form_date.day, form_date.month, form_date.year, place=place, address_color=None)
        _landscape_parcel_table(doc)
    remaining = word_forms.remaining_placeholders(doc)
    if remaining:
        raise ValueError(f'Mẫu "{template.name}" còn ô chưa điền được: {", ".join(sorted(remaining))}')
    co_owners = form_data.get('chung_quyen')
    if co_owners is not None:
        _add_co_ownership_page(doc, co_owners, place, form_date)
    if form_data.get('chu_ky'):
        _place_signature(doc, form_data['chu_ky'], _compact(form_data.get('ho_ten')).upper())
    id_card_images = [image for image in (form_data.get('anh_cccd') or ()) if image]
    if id_card_images:
        multi_section = len(doc.sections) > 1       # sau trang khổ ngang (Danh sách các thửa đất, trang 15a): trang CCCD là phần khổ của đơn,
        if multi_section:                           # phần mới đã sang trang sẵn
            _end_section(doc, deepcopy(doc.sections[0]._sectPr))
        _add_id_card_page(doc, id_card_images, page_break=not multi_section)
    return doc


SIGNATURE_HEIGHT_MM = 15          # chiều cao ảnh chữ ký trên đơn
ID_CARD_WIDTH_MM = 85.6          # CCCD in đúng cỡ thật


def _drop_blank_paragraphs(doc, max_drop=3):
    """Đơn có chữ ký: bỏ tối đa max_drop đoạn trống (không chữ, không ảnh) phía trên mục "1. Người sử dụng đất" — ảnh chữ ký + họ tên cao
    ~20 mm, ba dòng trống của mẫu ~24 mm: đơn một thửa vừa một trang A4 như khi chưa có chữ ký."""
    blank = []
    for paragraph in doc.paragraphs:
        if paragraph.text.strip().startswith('1.'):
            break
        if not paragraph.text.strip() and not paragraph._p.findall('.//' + qn('w:drawing')) and not paragraph._p.findall('.//' + qn('w:br')):
            blank.append(paragraph)
    for paragraph in blank[1:1 + max_drop]:              # giữ đoạn trống đầu tiên (ngay dưới quốc hiệu)
        paragraph._p.getparent().remove(paragraph._p)


def _add_signature(cell, png, name, indent=None):
    """Ảnh chữ ký rồi họ tên, canh giữa; indent: thụt trái của khối ký trong ô (khối ký cuối bảng thửa nằm nửa phải trang)."""
    paragraph = cell.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.paragraph_format.left_indent = indent
    paragraph.paragraph_format.space_before = Mm(1)
    paragraph.paragraph_format.space_after = Mm(0)
    paragraph.add_run().add_picture(io.BytesIO(png), height=Mm(SIGNATURE_HEIGHT_MM))
    if name:
        name_paragraph = cell.add_paragraph()
        name_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        name_paragraph.paragraph_format.left_indent = indent
        name_paragraph.paragraph_format.space_after = Mm(0)
        name_paragraph.add_run(name).bold = True


def _place_signature(doc, png, name):
    """Ảnh chữ ký + họ tên in hoa dưới khối "Người kê khai … (Ký[,| và] ghi rõ họ tên…)" (ô phải của bảng ký cuối trang đơn); mẫu nhiều thửa
    thêm ở khối ký cuối bảng Danh sách các thửa đất — canh giữa, cùng thụt trái với khối đó (don_word.BLOCK_SIGN_THUT_MM) nên chữ
    ký nằm ngay dưới, thẳng tâm với "Người kê khai"."""
    for table in doc.tables:
        for cell in (candidate for row in table.rows for candidate in row.cells):
            if 'ghi rõ họ tên' in cell.text and not any(element.tag == qn('w:drawing') for element in cell._tc.iter()):
                _add_signature(cell, png, name, cell.paragraphs[0].paragraph_format.left_indent)
                break


def _add_id_card_page(doc, images, page_break=True):
    """Trang cuối: các mặt thẻ (bytes JPEG) đúng cỡ thật, giữa trang, cách nhau 12 mm. page_break=False: phần (section) mới vừa mở đã sang
    trang (sau trang 15a) — không thêm ngắt trang."""
    if page_break:
        paragraph = doc.add_paragraph()
        paragraph.add_run().add_break(WD_BREAK.PAGE)
    for index, image in enumerate(images):
        image_paragraph = doc.add_paragraph()
        image_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        image_paragraph.paragraph_format.space_before = Mm(12 if index else 6)
        image_paragraph.paragraph_format.space_after = Mm(0)
        image_paragraph.add_run().add_picture(io.BytesIO(image), width=Mm(ID_CARD_WIDTH_MM))


# ---------------------------------------------------------------------------------------------------------------------------------
# TRANG CHUNG QUYỀN — Mẫu số 15a "Danh sách những người sử dụng chung thửa đất, sở hữu chung tài sản gắn liền với đất" (27/11/2026,
# người dùng: form có ô tick "Có chung quyền", tick thì nhập danh sách thành viên, đơn in kèm trang 15a đã điền; mọi mẫu đơn). Mẫu Word
# data/templates/word/Mẫu số 15a (Thành viên chung quyền).docx (khổ A4 ngang, LibreOffice lưu) chép vào cuối đơn — sau trang Danh sách
# các thửa đất của mẫu nhiều thửa, trước trang CCCD — thành một phần (section) khổ ngang riêng: đơn giữ khổ của mẫu đơn, trang CCCD sau
# đó lại khổ của đơn. Bảng thành viên: viền ô của LibreOffice (từng ô, cạnh trên / trái) đổi thành viền cả bảng (Word kẻ như mẫu, bản xem
# trước / in vẽ được); đoạn không có khoảng cách riêng nhận khoảng cách của kiểu Normal của mẫu 15a (đơn có Normal khác). Mẫu có 8 dòng
# sẵn: ít người hơn → dòng còn lại để trống (viết tay), nhiều hơn → thêm dòng. Dòng ký: địa danh + ngày như đơn; chữ ký điện thoại (khi
# có) in dưới "(Ký và ghi rõ họ tên)" như khối ký của đơn (_place_signature).
# ---------------------------------------------------------------------------------------------------------------------------------
CO_OWNERSHIP_TEMPLATE = 'Mẫu số 15a (Thành viên chung quyền).docx'
CO_OWNER_FIELDS = ('ho_ten', 'nam_sinh', 'loai_giay_to', 'so_giay_to', 'ngay_cap', 'noi_cap', 'dia_chi')   # cột (2)–(8) của bảng 15a
CHECK_MARK = '☒'                      # ô "Sử dụng chung thửa đất: □" của mẫu (đơn đăng ký đất đai: luôn là sử dụng chung thửa đất)


def co_ownership_template_path():
    """Đường dẫn mẫu 15a: cùng thư mục với ba mẫu đơn (config.WORD_RESIDENTIAL_LAND)."""
    return Path(config.WORD_RESIDENTIAL_LAND).parent / CO_OWNERSHIP_TEMPLATE


def entered_members(members):
    """Các dòng thành viên đã nhập (có chữ ở ít nhất một ô) — dòng trống không vào trang 15a."""
    return [member for member in (members or []) if any(_compact(member.get(field)) for field in CO_OWNER_FIELDS)]


def _end_section(doc, new_properties):
    """Kết thúc phần (section) đang ở cuối tài liệu tại đây (phần sau sang trang mới) và cho phần sau thuộc tính `new_properties` (w:sectPr):
    sectPr của thân chuyển vào đoạn cuối — đoạn trống có sẵn, không có (ba mẫu đơn kết thúc bằng bảng ký) thì một đoạn mới cao 1 pt cho
    khỏi đẩy trang đơn đã kín sang trang sau; thân nhận `new_properties`."""
    body = doc.element.body
    old_properties = body.sectPr
    last = old_properties.getprevious()
    if (last is None or last.tag != _P or ''.join(last.itertext()).strip() or last.find('.//' + qn('w:drawing')) is not None
            or last.find('.//' + qn('w:br')) is not None or last.find(f'{qn("w:pPr")}/{qn("w:sectPr")}') is not None):
        paragraph = doc.add_paragraph()
        paragraph.paragraph_format.space_before = paragraph.paragraph_format.space_after = Pt(0)
        paragraph.paragraph_format.line_spacing = Pt(1)
        last = paragraph._p
    body.remove(old_properties)
    last.set_sectPr(old_properties)
    body.append(new_properties)


# Trang DANH SÁCH CÁC THỬA ĐẤT của mẫu nhiều thửa khổ ngang (27/11/2026, người dùng: "Sửa bảng DANH SÁCH CÁC THỬA ĐẤT sang khổ ngang"):
# đoạn ngắt trang trước tiêu đề thành chỗ ngắt phần (section) — trang đơn giữ khổ của mẫu, trang danh sách là phần riêng cùng cỡ giấy xoay
# ngang, lề LANDSCAPE_MARGIN_MM; bảng giãn hết bề ngang, độ rộng cột theo nội dung (PARCEL_COLUMN_RATIOS — STT, Thửa, Tờ hẹp; Địa chỉ, Nguồn gốc rộng),
# tiêu đề cột bỏ các chỗ xuống dòng ép sẵn cho cột hẹp khổ dọc; khối ký vẫn ở nửa phải trang.
LANDSCAPE_MARGIN_MM = 20
PARCEL_COLUMN_RATIOS = (5, 8, 8, 24, 9, 9, 12, 25)     # Số thứ tự, Thửa, Tờ, Địa chỉ, Diện tích, Mục đích, Thời hạn, Nguồn gốc (%)


def _landscape_parcel_table(doc):
    """Đưa trang Danh sách các thửa đất (create_land_table) sang phần khổ ngang. Không thấy tiêu đề / bảng (mẫu bị sửa) → để nguyên."""
    body = doc.element.body
    heading = next((break_paragraph for break_paragraph in body.iterchildren(_P) if ''.join(break_paragraph.itertext()).strip().startswith('DANH SÁCH CÁC THỬA')), None)
    tables = body.findall(_TBL)
    if heading is None or not tables or body.index(tables[-1]) < body.index(heading):
        return
    previous = heading.getprevious()
    breaks = [break_element for break_element in previous.iter(qn('w:br')) if break_element.get(qn('w:type')) == 'page'] if previous is not None and previous.tag == _P else []
    if breaks and not ''.join(previous.itertext()).strip():
        for break_element in breaks:                                  # đoạn chỉ có ngắt trang → chính nó mang chỗ ngắt phần
            run = break_element.getparent()
            run.remove(break_element)
            if run.tag == _R and not len([child for child in run if child.tag != qn('w:rPr')]):
                run.getparent().remove(run)
        break_paragraph = previous
    else:
        break_paragraph = OxmlElement('w:p')
        heading.addprevious(break_paragraph)
    original_properties = body.sectPr
    break_paragraph.set_sectPr(deepcopy(original_properties))
    section = doc.sections[-1]
    width, height = section.page_width, section.page_height
    section.orientation = WD_ORIENT.LANDSCAPE
    section.page_width, section.page_height = max(width, height), min(width, height)
    section.left_margin = section.right_margin = section.top_margin = section.bottom_margin = Mm(LANDSCAPE_MARGIN_MM)
    usable_width = section.page_width - 2 * Mm(LANDSCAPE_MARGIN_MM)
    table = doc.tables[-1]
    table.autofit = False
    widths = [int(usable_width * child / 100) for child in PARCEL_COLUMN_RATIOS]
    for grid_column, column_width in zip(table._tbl.tblGrid.gridCol_lst, widths):
        grid_column.w = column_width
    for row in table.rows[:-1]:
        for cell, column_width in zip(row.cells, widths):
            cell.width = column_width
    table.rows[-1].cells[0].width = sum(widths)
    for cell in table.rows[0].cells:                           # tiêu đề cột: bỏ xuống dòng ép sẵn cho cột hẹp khổ dọc
        for cell_paragraph in cell.paragraphs:
            if cell_paragraph.runs:
                text = ' '.join(cell_paragraph.text.split())
                for run in cell_paragraph.runs[1:]:
                    run._r.getparent().remove(run._r)
                cell_paragraph.runs[0].text = text
    for cell_paragraph in table.rows[-1].cells[0].paragraphs:           # khối ký: nửa phải trang
        if cell_paragraph.paragraph_format.left_indent is not None:
            cell_paragraph.paragraph_format.left_indent = Emu(int(usable_width / 2))


def _write_co_owner_cell(cell, text):
    """Ô bảng 15a: bỏ các run sẵn có (run trống của LibreOffice), ghi `text` bằng định dạng dấu đoạn của ô (Times New Roman 14 của mẫu)."""
    paragraph = cell.paragraphs[0]
    for run in paragraph._p.findall(_R):
        paragraph._p.remove(run)
    if text:
        run = paragraph.add_run(text)
        ppr = paragraph._p.pPr
        rpr = ppr.find(qn('w:rPr')) if ppr is not None else None
        if rpr is not None:
            run._r.insert(0, deepcopy(rpr))


def _add_co_ownership_page(doc, members, place, form_date):
    """Chép trang 15a đã điền vào cuối `doc` (phần khổ ngang mới). members: [{ho_ten, nam_sinh, loai_giay_to, so_giay_to, ngay_cap, noi_cap,
    dia_chi}] (dòng trống bỏ qua). Thiếu mẫu → ValueError."""
    template = co_ownership_template_path()
    if not template.is_file():
        raise ValueError(f'Thiếu mẫu Word "{template.name}" trong data/templates/word/')
    template_doc = Document(template)
    if len(template_doc.tables) < 2 or len(template_doc.tables[0].rows) < 4 or len(template_doc.tables[0].columns) < 1 + len(CO_OWNER_FIELDS):
        raise ValueError(f'Mẫu "{template.name}" không đúng bố cục Mẫu số 15a (bảng thành viên + khối ký)')
    for paragraph in template_doc.paragraphs:                               # ô "Sử dụng chung thửa đất: □" — ô đầu tiên của đoạn
        run = next((run for run in paragraph.runs if '□' in run.text), None)
        if run is not None:
            run.text = run.text.replace('□', CHECK_MARK, 1)
            break
    table = template_doc.tables[0]
    members = entered_members(members)
    template_row = table.rows[-1]._tr
    for _ in range(len(members) - (len(table.rows) - 3)):          # 3 dòng tiêu đề; mẫu có 8 dòng sẵn
        new_row = deepcopy(template_row)
        table._tbl.append(new_row)
        _write_co_owner_cell(table.rows[-1].cells[0], str(len(table.rows) - 3))
    for row, member in zip(table.rows[3:], members):
        values = {**{field: _compact(member.get(field)) for field in CO_OWNER_FIELDS}, 'ho_ten': _compact(member.get('ho_ten')).upper(), 'nam_sinh': _birth_year(member.get('nam_sinh'))}
        for cell, field in zip(row.cells[1:], CO_OWNER_FIELDS):
            _write_co_owner_cell(cell, values[field])
    tpr = table._tbl.tblPr                                   # viền cả bảng thay viền từng ô của LibreOffice
    for cell_element in table._tbl.iter(qn('w:tc')):
        for border_element in cell_element.findall(f'{qn("w:tcPr")}/{qn("w:tcBorders")}'):
            border_element.getparent().remove(border_element)
    borders = OxmlElement('w:tblBorders')
    for side in ('top', 'left', 'bottom', 'right', 'insideH', 'insideV'):
        borders.append(OxmlElement(f'w:{side}', {qn('w:val'): 'single', qn('w:sz'): '4', qn('w:space'): '0', qn('w:color'): '000000'}))
    layout = tpr.find(qn('w:tblLayout'))
    if layout is not None:
        layout.addprevious(borders)
    else:
        tpr.append(borders)
    signing_paragraph = next((paragraph for cell in (candidate_cell for run in template_doc.tables[1].rows for candidate_cell in run.cells) for paragraph in cell.paragraphs if 'ngày' in paragraph.text), None)
    if signing_paragraph is not None:                                       # "………………… , ngày … tháng … năm 2026" (trước chỗ xuống dòng đầu)
        leading_runs = []
        for run in signing_paragraph.runs:
            if run._r.find(qn('w:br')) is not None:
                break
            leading_runs.append(run)
        if leading_runs:
            leading_runs[0].text = f'{place}, ngày {_word_form_module().number_date(form_date.day)} tháng {_word_form_module().number_month(form_date.month)} năm {form_date.year}'
            for run in leading_runs[1:]:
                run.text = ''
    spacing = template_doc.styles.element.find(f'{qn("w:style")}[@{qn("w:styleId")}="Normal"]/{qn("w:pPr")}/{qn("w:spacing")}')
    if spacing is not None:                                   # Normal của đơn khác Normal của mẫu 15a
        for paragraph in template_doc.element.body.iter(_P):
            ppr = paragraph.get_or_add_pPr()
            if ppr.spacing is None:
                ppr._insert_spacing(deepcopy(spacing))
    body = doc.element.body
    _end_section(doc, deepcopy(template_doc.element.body.sectPr))
    for element in list(template_doc.element.body):
        if element.tag != qn('w:sectPr'):
            body.sectPr.addprevious(element)


def form_filename(form_kind, form_data):
    """Tên file Word tải về, như Bước 3: Don_<tên>_To<tờ>_Thua<thửa>.docx (một thửa) / Don_<tên>_<n>_thua.docx (nhiều thửa)."""
    safe_filename = _word_form_module().safe_filename
    name = safe_filename(_compact(form_data.get('ho_ten'))) or 'dang_ky'
    if form_kind == 'nnN':
        return f'Don_{name}_{len(entered_parcels(form_data))}_thua.docx'
    sheet, parcel = safe_filename(_compact(form_data.get('to'))), safe_filename(_compact(form_data.get('thua')))
    return f'Don_{name}_To{sheet}_Thua{parcel}.docx' if sheet and parcel else f'Don_{name}.docx'


def docx_bytes(doc):
    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


# ---------------------------------------------------------------------------------------------------------------------------------
# THÔNG BÁO KẾT QUẢ ĐĂNG KÝ ĐẤT ĐAI (16/11/2026, người dùng gửi Phụ lục 01 "Mẫu đơn ĐK và Xác nhận": "làm thêm phần THÔNG BÁO KẾT QUẢ
# ĐĂNG KÝ ĐẤT ĐAI"): văn bản UBND cấp xã gửi người đăng ký, dựng từ CHÍNH các ô của đơn (mục 1–3) + bốn ô riêng của thông báo (số, ngày,
# nội dung xác nhận (6), nơi nhận). Không có mẫu Word: dựng bằng python-docx theo thể thức văn bản hành chính (Nghị định 30/2020/NĐ-CP —
# Times New Roman 13, A4, lề trên / dưới 20 mm, trái 30 mm, phải 15 mm), bản xem trước / in / PDF đi qua form_html như đơn.
# Đơn nhiều thửa: mục 2 ghi tổng số thửa + bảng các thửa (mẫu thông báo chỉ có chỗ cho một thửa — như mẫu đơn kê nhiều thửa theo Danh
# sách các thửa đất).
# ---------------------------------------------------------------------------------------------------------------------------------
NOTICE_FONT_SIZE = 13                       # cỡ chữ thân thông báo (pt)
# Mức trình bày (18/11/2026, người dùng in 245 thông báo hai mặt: một nửa tràn trang sau chỉ còn khối Nơi nhận / ký tên): dựng ở mức đầu, ước
# chiều cao (_estimated_height_mm) — không vừa một trang thì co dần (cỡ chữ thân, cỡ chữ bảng thửa, giãn dòng, khoảng cách). Không mức nào vừa
# một trang (bảng nhiều thửa) thì lấy mức đầu tiên vừa HAI trang (một tờ in hai mặt), khối ký luôn đi cùng đoạn trước nó.
# (cỡ thân, cỡ bảng, giãn dòng, cách sau đoạn, cách trên / dưới tên thông báo)
NOTICE_LAYOUTS = ((13, 11, 1.15, 3, 18, 12), (13, 10, 1.0, 2, 10, 6), (12, 9, 1.0, 1, 6, 4), (11, 8, 1.0, 0, 4, 3))
PAGE_TEXT_HEIGHT_MM = 297 - 20 - 20     # A4 trừ lề trên / dưới của thông báo
# _estimated_height_mm đo bằng LibreOffice (2–19 thửa, bốn mức): ước tới 1,03 trang vẫn in vừa, từ 1,07 thì tràn → chỉ nhận tới 1,0 (chừa chỗ
# cho chữ thật dài hơn dữ liệu đo và Word ngắt dòng khác LibreOffice)
PAGE_FIT_THRESHOLD = 1.0
NOTICE_NUMBER_SUFFIX = 'TB-ĐKĐĐ'                # ký hiệu sau số thông báo — mẫu: "Số: … /TB-ĐKĐĐ…."
NOTICE_ITEM5_TEXT = ('5. Thông báo này chỉ ghi nhận thông tin về hiện trạng sử dụng đất theo kê khai của người sử dụng đất, không làm phát '
               'sinh, xác lập hoặc công nhận quyền sử dụng đất và không phải là căn cứ pháp lý để người sử dụng đất thực hiện các quyền '
               'của người sử dụng đất theo quy định của pháp luật.')
DEFAULT_RECIPIENTS = '- Người sử dụng đất;\n- Lưu: VT.'


def authority_lines(addressee):
    """'Ủy ban nhân dân xã Cẩm Lý' → ('ỦY BAN NHÂN DÂN', 'XÃ CẨM LÝ') — hai dòng tên cơ quan ở góc trái thông báo; chữ khác → (chữ in hoa, '')."""
    text = _compact(addressee)
    match = re.match(r'(?i)(?:ủy|uỷ) ban nhân dân\s+(.+)', text)
    return ('ỦY BAN NHÂN DÂN', match.group(1).upper()) if match else (text.upper(), '')


def submitted_documents(form_data):
    """Các giấy tờ nộp kèm đã ghi ở mục 3 của đơn (bỏ ô trống)."""
    return [document for document in (_compact(value) for value in (form_data.get('giay_to') or [])) if document]


def default_confirmation(form_data, registration_date):
    """Nội dung xác nhận (6) khi ô để trống — hướng dẫn (6) của mẫu: thời điểm đăng ký, thành phần hồ sơ đã nộp, tình trạng tranh chấp."""
    documents_text = '; '.join(['Đơn đăng ký đất đai', *submitted_documents(form_data)])
    return '\n'.join([f'- Thời điểm đăng ký đất đai: ngày {registration_date}.', f'- Thành phần hồ sơ đã kê khai, nộp để đăng ký: {documents_text}.',
                      '- Tình trạng tranh chấp: không có tranh chấp.'])


def _purpose_text(form_kind, code):
    """Mục đích in trên thông báo — như đơn: mẫu đất ở "Đất ở (ONT)", mẫu nông nghiệp in mã."""
    code = _land_code(code)
    return (f'Đất ở ({code})' if form_kind == 'dat_o' else code) if code else ''


def _notice_paragraph(parent, runs=(), alignment=None, indent_mm=0.0, space_before=0, space_after=3, line_spacing=1.15, font_size=NOTICE_FONT_SIZE):
    """Một đoạn của thông báo (parent: Document / ô bảng): runs = [(chữ, đậm, nghiêng)]; khoảng cách, giãn dòng, thụt dòng đầu (mm) ghi thẳng
    vào đoạn và cỡ chữ vào từng run — form_html đọc ở đó, không đọc kiểu Normal."""
    paragraph = parent.add_paragraph()
    paragraph_format = paragraph.paragraph_format
    paragraph_format.alignment = alignment
    paragraph_format.space_before, paragraph_format.space_after, paragraph_format.line_spacing = Pt(space_before), Pt(space_after), line_spacing
    if indent_mm:
        paragraph_format.first_line_indent = Mm(indent_mm)
    for text, bold, italic in runs:
        run = paragraph.add_run(text)
        run.bold, run.italic, run.font.size = bold or None, italic or None, Pt(font_size)
    return paragraph


def _drop_first_cell_paragraph(cell):
    """Đoạn trống sẵn của ô bảng mới (python-docx tạo một đoạn mỗi ô) — xóa để ô chỉ còn các đoạn tự thêm."""
    first = cell.paragraphs[0]
    first._p.getparent().remove(first._p)


def _borderless_table(doc, widths_mm):
    table = doc.add_table(rows=1, cols=len(widths_mm))
    table.autofit = False
    for column, width in zip(table.columns, widths_mm):
        column.width = Mm(width)
        for cell in column.cells:
            cell.width = Mm(width)
    return table


@loi_rust_tep.choose(_rust_notice)
def create_notice(form_kind, form_data, notice_fields=None):
    """THÔNG BÁO KẾT QUẢ ĐĂNG KÝ ĐẤT ĐAI — dựng ở mức trình bày lớn nhất vừa một trang A4 (NOTICE_LAYOUTS); không mức nào vừa thì mức lớn nhất
    vừa hai trang (một tờ in hai mặt), không có thì mức nhỏ nhất. Tham số như _build_notice."""
    two_page = None
    for layout in NOTICE_LAYOUTS:
        doc = _build_notice(form_kind, form_data, notice_fields, layout)
        pages = _estimated_height_mm(doc) / (PAGE_TEXT_HEIGHT_MM * PAGE_FIT_THRESHOLD)
        if pages <= 1:
            return doc
        if two_page is None and pages <= 2:
            two_page = doc
    return two_page or doc


def _build_notice(form_kind, form_data, notice_fields, layout):
    """THÔNG BÁO KẾT QUẢ ĐĂNG KÝ ĐẤT ĐAI của đơn `form_data` (cùng dict create_form nhận; mẫu 'residential_land' / 'nn1' / 'nnN') → Document.
    notice_fields: so (số thông báo — trống: chừa chỗ viết tay), ngay (date ký thông báo — thiếu: hôm nay), ngay_dk (chữ ngày đăng ký trong nội dung
    xác nhận mặc định — thiếu: ngày ký), xac_nhan (nội dung xác nhận (6), mỗi dòng một ý — trống: default_confirmation), noi_nhan (trống:
    DEFAULT_RECIPIENTS); kinh_gui / dia_danh của d như create_form (cơ quan thông báo = nơi nhận đơn)."""
    notice_fields = notice_fields or {}
    body_size, table_size, line_spacing, paragraph_spacing, title_space_before, title_space_after = layout
    word_forms = _word_form_module()
    notice_date = notice_fields.get('ngay') or today()
    place = _compact(form_data.get('dia_danh') or default_place()) or BLANK_SHORT
    authority_top, authority_bottom = authority_lines(form_data.get('kinh_gui') or default_addressee())
    doc = Document()
    section = doc.sections[0]
    section.page_width, section.page_height = Mm(210), Mm(297)
    section.top_margin, section.bottom_margin, section.left_margin, section.right_margin = Mm(20), Mm(20), Mm(30), Mm(15)
    style = doc.styles['Normal']
    style.font.name, style.font.size = 'Times New Roman', Pt(body_size)
    style.element.get_or_add_rPr().get_or_add_rFonts().set(qn('w:eastAsia'), 'Times New Roman')
    center, justify = WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.JUSTIFY

    # đầu văn bản: tên cơ quan + số (trái), quốc hiệu + địa danh, ngày (phải)
    table = _borderless_table(doc, (70, 95))
    left_cell, right_cell = table.rows[0].cells
    for cell in (left_cell, right_cell):
        _drop_first_cell_paragraph(cell)
    _notice_paragraph(left_cell, [(authority_top, True, False)], center, space_after=0, line_spacing=1, font_size=13)
    if authority_bottom:
        _notice_paragraph(left_cell, [(authority_bottom, True, False)], center, space_after=0, line_spacing=1, font_size=13)
    _notice_paragraph(left_cell, [('_' * 10, False, False)], center, space_after=6, line_spacing=0.6, font_size=13)
    number = _compact(notice_fields.get('so'))
    number = number if '/' in number else f'{number or "      "}/{NOTICE_NUMBER_SUFFIX}'
    _notice_paragraph(left_cell, [(f'Số: {number}', False, False)], center, space_after=0, line_spacing=1, font_size=13)
    _notice_paragraph(right_cell, [('CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM', True, False)], center, space_after=0, line_spacing=1, font_size=12)
    _notice_paragraph(right_cell, [('Độc lập - Tự do - Hạnh phúc', True, False)], center, space_after=0, line_spacing=1, font_size=13)
    _notice_paragraph(right_cell, [('_' * 26, False, False)], center, space_after=6, line_spacing=0.6, font_size=13)
    _notice_paragraph(right_cell, [(f'{place}, ngày {word_forms.number_date(notice_date.day)} tháng {word_forms.number_month(notice_date.month)} năm {notice_date.year}', False, True)],
             center, space_after=0, line_spacing=1, font_size=13)

    _notice_paragraph(doc, [('THÔNG BÁO KẾT QUẢ ĐĂNG KÝ ĐẤT ĐAI', True, False)], center, space_before=title_space_before, space_after=title_space_after, font_size=14)

    def item(runs, indent_mm=10, space_after=None):
        return _notice_paragraph(doc, runs, justify, indent_mm=indent_mm, space_after=paragraph_spacing if space_after is None else space_after, line_spacing=line_spacing, font_size=body_size)

    def label(text):
        return (text, False, False)

    def value_run(text, blank=BLANK_LONG):
        return (_compact(text) or blank, True, False)

    item([('1. Thông tin người sử dụng đất, chủ sở hữu tài sản gắn liền với đất, người quản lý đất (1):', True, False)])
    item([label('a) Tên: '), value_run(_printed_name(form_data))])
    item([label('b) Giấy tờ nhân thân/pháp nhân: '), value_run(f'CCCD {_compact(form_data.get("cccd"))}' if _compact(form_data.get('cccd')) else '', BLANK_ID_CARD)])
    item([label('c) Địa chỉ: '), value_run(form_data.get('dia_chi'))])
    item([('2. Thông tin về thửa đất đăng ký (2):', True, False)])
    if form_kind == 'nnN':
        parcels = entered_parcels(form_data)
        item([label('Tổng số thửa đất: '), value_run(str(len(parcels)) if parcels else '', BLANK_SHORT), label('; thông tin từng thửa như sau:')])
        _notice_parcel_table(doc, form_kind, parcels, table_size)
    else:
        shared, private = _shared_private_areas(form_data.get('dien_tich'), form_data.get('dt_chung'))
        item([label('a) Thửa đất số: '), value_run(form_data.get('thua'), BLANK_SHORT), label('; b) Tờ bản đồ số: '), value_run(form_data.get('to'), BLANK_SHORT)])
        item([label('c) Địa chỉ: '), value_run(form_data.get('dia_chi_thua'))])
        item([label('d) Diện tích: '), value_run(_area_text(form_data.get('dien_tich')), BLANK_NARROW), label(' m²: sử dụng chung: '), value_run(shared, BLANK_NARROW),
             label(' m²; sử dụng riêng: '), value_run(private, BLANK_NARROW), label(' m²')])
        item([label('Diện tích quản lý: '), value_run('', BLANK_NARROW), label(' m²')], indent_mm=14)
        item([label('đ) Đang sử dụng/quản lý vào mục đích: '), value_run(_purpose_text(form_kind, form_data.get('loai_dat')), BLANK_NARROW), label(', từ thời điểm: '),
             value_run(_start_date_text(form_data.get('thoi_diem')), BLANK_NARROW)])
        item([label('e) Thời hạn đề nghị được sử dụng đất (3): '), value_run(_term_text(form_data.get('thoi_han')), BLANK_SHORT)])
        item([label('g) Nguồn gốc sử dụng đất (4): '), value_run(form_data.get('nguon_goc'))])
    item([('3. Giấy tờ người sử dụng đất, chủ sở hữu tài sản gắn liền với đất, người quản lý đất đã nộp (5):', True, False)])
    for line in submitted_documents(form_data) or [DOTTED_LINE]:
        item([label(f'- {line}' if line != DOTTED_LINE else line)])
    item([('4. Nội dung xác nhận của Ủy ban nhân dân cấp xã (6):', True, False)])
    registration_date = _compact(notice_fields.get('ngay_dk')) or notice_date.strftime('%d/%m/%Y')
    for line in (_compact_lines(notice_fields.get('xac_nhan')) or default_confirmation(form_data, registration_date).split('\n')):
        item([label(line)])
    last_item = item([label(NOTICE_ITEM5_TEXT)], space_after=max(paragraph_spacing * 3, 6))
    last_item.paragraph_format.keep_with_next = True                 # khối Nơi nhận / ký tên không đứng một mình ở trang sau

    # nơi nhận (trái) + cơ quan ký (phải) — mẫu: "………… (7) (Ký tên đóng dấu)", (7) = UBND cấp xã nơi có đất
    table = _borderless_table(doc, (75, 90))
    left_cell, right_cell = table.rows[0].cells
    for cell in (left_cell, right_cell):
        _drop_first_cell_paragraph(cell)
    _notice_paragraph(left_cell, [('Nơi nhận:', True, True)], space_after=0, line_spacing=1, font_size=12)
    for line in _compact_lines(notice_fields.get('noi_nhan')) or DEFAULT_RECIPIENTS.split('\n'):
        _notice_paragraph(left_cell, [(line, False, False)], space_after=0, line_spacing=1, font_size=11)
    _notice_paragraph(right_cell, [(' '.join(line for line in (authority_top, authority_bottom) if line), True, False)], center, space_after=0, line_spacing=1, font_size=13)
    _notice_paragraph(right_cell, [('(Ký tên, đóng dấu)', False, True)], center, space_after=0, line_spacing=1, font_size=13)
    _keep_row_together(table.rows[0])
    return doc


def _keep_row_together(row):
    """Hàng bảng không bị chia đôi qua hai trang (w:cantSplit)."""
    from docx.oxml import OxmlElement
    trPr = row._tr.get_or_add_trPr()
    trPr.append(OxmlElement('w:cantSplit'))


def _repeat_header_row(row):
    """Hàng tiêu đề bảng in lại ở đầu trang sau khi bảng sang trang (w:tblHeader)."""
    from docx.oxml import OxmlElement
    row._tr.get_or_add_trPr().append(OxmlElement('w:tblHeader'))


# ước chiều cao khi in (mm) — Times New Roman: bề ngang chữ theo loại (em), đậm rộng hơn ~8 %, dòng đơn ~1,15 em; xuống dòng theo từ
_EM_MM = 25.4 / 72


def _char_width_em(char):
    if char == ' ':
        return 0.25
    if char.isdigit():
        return 0.5
    if char.isupper():
        return 0.68
    if char.isalpha():
        return 0.46
    return 0.33


def _line_count(runs, width_mm, indent_mm, default_size):
    """Số dòng của các run khi ngắt theo từ trong bề ngang width_mm (dòng đầu thụt indent_mm)."""
    words = []                                                   # (bề ngang từ, bề ngang dấu cách sau) theo mm
    for run in runs:
        scale = (run.font.size.pt if run.font.size else default_size) * _EM_MM * (1.08 if run.bold else 1.0)
        for index, part in enumerate(run.text.split(' ')):
            if index:
                words.append((0.0, 0.25 * scale))
            if part:
                words.append((sum(_char_width_em(char) for char in part) * scale, 0.0))
    lines, current_width, limit = 1, 0.0, width_mm - indent_mm
    pending_space = 0.0
    for word_width, space_width in words:
        if space_width:
            pending_space += space_width
            continue
        if current_width and current_width + pending_space + word_width > limit:
            lines, current_width, limit = lines + 1, word_width, width_mm
        else:
            current_width += pending_space + word_width
        pending_space = 0.0
        while current_width > limit:                                       # từ dài hơn cả dòng
            lines, current_width = lines + 1, current_width - limit
            limit = width_mm
    return lines


def _paragraph_height_mm(paragraph, width_mm):
    paragraph_format = paragraph.paragraph_format
    runs = paragraph.runs
    font_size = max((run.font.size.pt for run in runs if run.font.size), default=NOTICE_FONT_SIZE)
    indent_mm = paragraph_format.first_line_indent.mm if paragraph_format.first_line_indent else 0
    line_count = _line_count(runs, width_mm, indent_mm, font_size)
    line_spacing = paragraph_format.line_spacing if isinstance(paragraph_format.line_spacing, float) else 1.0
    space_before = paragraph_format.space_before.pt if paragraph_format.space_before is not None else 0
    space_after = paragraph_format.space_after.pt if paragraph_format.space_after is not None else 0
    return line_count * font_size * 1.15 * line_spacing * _EM_MM + (space_before + space_after) * _EM_MM


def _estimated_height_mm(doc):
    """Ước chiều cao phần thân của thông báo khi in (mm): đoạn theo số dòng (bề ngang chữ / bề ngang dòng), bảng theo ô cao nhất mỗi hàng."""
    from docx.table import Table
    from docx.text.paragraph import Paragraph
    section = doc.sections[0]
    width_mm = (section.page_width - section.left_margin - section.right_margin) / 36000
    height_mm = 0.0
    for element in doc.element.body.iterchildren():
        if element.tag == qn('w:p'):
            height_mm += _paragraph_height_mm(Paragraph(element, doc), width_mm)
        elif element.tag == qn('w:tbl'):
            for row in Table(element, doc).rows:
                # lề trong ô mặc định 1,9 mm mỗi bên (Word / LibreOffice)
                height_mm += max((sum(_paragraph_height_mm(paragraph, max(cell.width / 36000 - 3.8, 5)) for paragraph in cell.paragraphs) for cell in row.cells), default=0) + 0.6
    return height_mm


def _compact_lines(value):
    """Ô nhiều dòng → các dòng có chữ (gọn khoảng trắng)."""
    return [line for line in (_compact(raw_line) for raw_line in str(value or '').splitlines()) if line]


def _notice_parcel_table(doc, form_kind, parcels, font_size=11):
    """Bảng các thửa của thông báo (đơn nhiều thửa): cột như Danh sách các thửa đất của mẫu đơn."""
    headings = ('STT', 'Thửa đất số', 'Tờ bản đồ số', 'Địa chỉ thửa đất', 'Diện tích (m²)', 'Sử dụng vào mục đích',
           'Thời hạn đề nghị được sử dụng đất', 'Nguồn gốc sử dụng đất')
    widths = (9, 13, 13, 27, 16, 18, 20, 49)       # cột nguồn gốc rộng: chữ dài, các cột số ngắn
    table = doc.add_table(rows=1 + max(len(parcels), 1), cols=len(headings))
    table.style = doc.styles['Table Grid']
    table.autofit = False
    for column, width in zip(table.columns, widths):
        column.width = Mm(width)
        for cell in column.cells:
            cell.width = Mm(width)
    center = WD_ALIGN_PARAGRAPH.CENTER

    def write_cell(cell, text, bold=False, alignment=center):
        _drop_first_cell_paragraph(cell)
        _notice_paragraph(cell, [(text, bold, False)], alignment, space_after=0, line_spacing=1, font_size=font_size)

    for cell, text in zip(table.rows[0].cells, headings):
        write_cell(cell, text, True)
    _repeat_header_row(table.rows[0])
    for index, parcel in enumerate(parcels, 1):
        values = (str(index), _compact(parcel.get('thua')), _compact(parcel.get('to')), _compact(parcel.get('dia_chi')), _area_text(parcel.get('dien_tich')),
                _purpose_text(form_kind, parcel.get('loai_dat')), _term_text(parcel.get('thoi_han')), _compact(parcel.get('nguon_goc')))
        for column_index, (cell, text) in enumerate(zip(table.rows[index].cells, values)):
            write_cell(cell, text, alignment=None if column_index in (3, 7) else center)
    if not parcels:
        for cell in table.rows[1].cells:
            write_cell(cell, '')
    _notice_paragraph(doc, [], space_after=3)


def notice_filename(form_kind, form_data):
    """Tên file Word của thông báo: như tên đơn (form_filename), đầu "ThongBao_" thay "Don_"."""
    return 'ThongBao_' + form_filename(form_kind, form_data).removeprefix('Don_')


# ---------------------------------------------------------------------------------------------------------------------------------
# Dựng HTML từ file Word đã điền (chỉ phần ba mẫu dùng: đoạn — canh lề, khoảng cách, thụt, run đậm / nghiêng / gạch chân / cỡ chữ, xuống
# dòng, ngắt trang; bảng — kẻ ô Table Grid, gộp ô ngang, độ rộng cột cố định). Chữ luôn đen (Bước 3 tô đỏ địa chỉ trong bảng).
# ---------------------------------------------------------------------------------------------------------------------------------
_P, _TBL, _R = qn('w:p'), qn('w:tbl'), qn('w:r')
_PAGE_BREAK = object()
_ALIGNMENTS = {'center': 'center', 'right': 'right', 'end': 'right', 'both': 'justify', 'distribute': 'justify'}


def _number(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _pt(value, default=0.0):
    """Twips (1/20 pt) của thuộc tính XML → pt."""
    number = _number(value)
    return default if number is None else number / 20


def _flag_on(rpr, tag):
    element = rpr.find(qn(tag)) if rpr is not None else None
    return element is not None and element.get(qn('w:val'), 'true') not in ('0', 'false', 'off', 'none')


class _Raw(str):
    """Mảnh HTML dựng sẵn (ảnh) — _paragraph_html không thoát chữ."""


def _drawing_html(drawing, part):
    """w:drawing → <img> data URI theo cỡ trong file Word (wp:extent, EMU → mm); không có ảnh / không đọc được → None."""
    blip = drawing.find('.//' + qn('a:blip'))
    extent = drawing.find('.//' + qn('wp:extent'))
    if blip is None or part is None:
        return None
    try:
        image_part = part.related_parts[blip.get(qn('r:embed'))]
        src = f'data:{image_part.content_type};base64,{base64.b64encode(image_part.blob).decode()}'
    except (KeyError, AttributeError):
        return None
    size_style = ''
    if extent is not None and _number(extent.get('cx')) and _number(extent.get('cy')):
        size_style = f'width:{_number(extent.get("cx")) / 36000:.2f}mm;height:{_number(extent.get("cy")) / 36000:.2f}mm;'
    return _Raw(f'<img src="{src}" alt="" style="{size_style}vertical-align:bottom">')


def _run_parts(run_element, part=None):
    """Run → [(chữ, CSS)] và _PAGE_BREAK ở chỗ ngắt trang; ảnh (w:drawing) → (_Raw <img>, '')."""
    rpr = run_element.find(qn('w:rPr'))
    style = ''.join(css for enabled, css in ((_flag_on(rpr, 'w:b'), 'font-weight:700;'), (_flag_on(rpr, 'w:i'), 'font-style:italic;'),
                                        (_flag_on(rpr, 'w:u'), 'text-decoration:underline;')) if enabled)
    size = _number(rpr.find(qn('w:sz')).get(qn('w:val'))) if rpr is not None and rpr.find(qn('w:sz')) is not None else None
    if size:
        style += f'font-size:{size / 2:g}pt;'
    out = []
    for child in run_element:
        if child.tag == qn('w:t'):
            out.append((child.text or '', style))
        elif child.tag in (qn('w:br'), qn('w:cr')):
            out.append(_PAGE_BREAK if child.get(qn('w:type')) == 'page' else ('\n', style))
        elif child.tag == qn('w:tab'):
            out.append(('\t', style))
        elif child.tag == qn('w:noBreakHyphen'):
            out.append(('-', style))
        elif child.tag == qn('w:drawing'):
            img = _drawing_html(child, part)
            if img:
                out.append((img, ''))
    return out


def _paragraph_css(paragraph_element, in_grid):
    """CSS của đoạn: canh lề, khoảng cách trước / sau, giãn dòng (mặc định kiểu Normal của mẫu: sau 10 pt, 1,15 dòng; trong bảng kẻ ô:
    0 pt, 1 dòng — như Table Grid), thụt lề."""
    properties = paragraph_element.find(qn('w:pPr'))

    def find(tag):
        return properties.find(qn(tag)) if properties is not None else None

    alignment_element, spacing_element, indent_element = find('w:jc'), find('w:spacing'), find('w:ind')
    alignment = _ALIGNMENTS.get(alignment_element.get(qn('w:val')) if alignment_element is not None else '', 'left')
    space_before, space_after, line_spacing = 0.0, (0.0 if in_grid else 10.0), (1.0 if in_grid else 1.15)
    if spacing_element is not None:
        space_before, space_after = _pt(spacing_element.get(qn('w:before')), space_before), _pt(spacing_element.get(qn('w:after')), space_after)
        if _number(spacing_element.get(qn('w:line'))) and spacing_element.get(qn('w:lineRule'), 'auto') == 'auto':
            line_spacing = _number(spacing_element.get(qn('w:line'))) / 240
    left_pt = indent_pt = 0.0
    if indent_element is not None:
        left_pt = _pt(indent_element.get(qn('w:left')) or indent_element.get(qn('w:start')))
        indent_pt = _pt(indent_element.get(qn('w:firstLine'))) - _pt(indent_element.get(qn('w:hanging')))
    return (f'text-align:{alignment};margin:{space_before:g}pt 0 {space_after:g}pt {left_pt:g}pt;line-height:{max(line_spacing, _MIN_LINE_HEIGHT):.3g};'
            f'text-indent:{indent_pt:g}pt')


def _paragraph_html(paragraph_element, in_grid=False, part=None):
    """Đoạn → [(HTML <p>, có chữ?)] tách tại ngắt trang (w:br type=page): phần đầu thuộc trang đang dựng, mỗi phần sau mở trang mới."""
    style = _paragraph_css(paragraph_element, in_grid)
    segments, current = [], []
    for run_element in paragraph_element.iter(_R):
        for item in _run_parts(run_element, part):
            if item is _PAGE_BREAK:
                segments.append(current)
                current = []
            else:
                current.append(item)
    segments.append(current)
    out = []
    for segment in segments:
        inner = ''.join(text if isinstance(text, _Raw) else f'<span style="{css}">{html.escape(text)}</span>' if css else html.escape(text) for text, css in segment if text)
        out.append((f'<p style="{style}">{inner or "&nbsp;"}</p>', bool(''.join(text for text, _ in segment).strip())))
    return out


def _has_borders(tpr):
    borders = tpr.find(qn('w:tblBorders')) if tpr is not None else None
    return borders is not None and any(side.get(qn('w:val')) not in (None, 'nil', 'none') for side in borders)


_BORDER_SIDES = {'top': 'top', 'left': 'left', 'start': 'left', 'bottom': 'bottom', 'right': 'right', 'end': 'right'}


def _cell_style(tc):
    """Thuộc tính style của <td> theo w:tcPr của ô: cạnh bị tắt viền trong Word (w:tcBorders … val nil / none) → bỏ viền cạnh đó (khối ký
    cuối bảng Danh sách các thửa đất không kẻ khung — don_word.set_staff_cell); w:vAlign center / bottom → chữ giữa / đáy ô theo
    chiều dọc (tiêu đề bảng thửa; mặc định của bản in là sát đỉnh ô). Không có gì → ''."""
    tcpr = tc.find(qn('w:tcPr'))
    if tcpr is None:
        return ''
    borders, vertical = tcpr.find(qn('w:tcBorders')), tcpr.find(qn('w:vAlign'))
    disabled = sorted({_BORDER_SIDES[side.tag.split('}')[1]] for side in (borders if borders is not None else ())
                 if side.tag.split('}')[1] in _BORDER_SIDES and side.get(qn('w:val')) in ('nil', 'none')})
    style = ''.join(f'border-{side}:none;' for side in disabled)
    style += {'center': 'vertical-align:middle;', 'bottom': 'vertical-align:bottom;'}.get(vertical.get(qn('w:val')) if vertical is not None else '', '')
    return f' style="{style}"' if style else ''


def _table_html(tbl, part=None):
    """Bảng → <table>: kẻ ô khi kiểu Table Grid hoặc có viền; tblLayout fixed → độ rộng cột theo tblGrid (%), không thì trình duyệt tự
    co (như Word tự khớp); gộp ô ngang (gridSpan) → colspan; viền riêng / canh dọc của ô (tcBorders nil, vAlign) → style của <td> (_cell_style)."""
    tpr = tbl.find(qn('w:tblPr'))
    style_element = tpr.find(qn('w:tblStyle')) if tpr is not None else None
    has_grid = (style_element is not None and style_element.get(qn('w:val')) == 'TableGrid') or _has_borders(tpr)
    layout = tpr.find(qn('w:tblLayout')) if tpr is not None else None
    column_widths = [_number(grid_column.get(qn('w:w'))) or 0 for grid_column in tbl.iterfind(f'{qn("w:tblGrid")}/{qn("w:gridCol")}')]
    fixed_layout = layout is not None and layout.get(qn('w:type')) == 'fixed' and sum(column_widths) > 0
    out = ['<table class="bang luoi">' if has_grid else '<table class="bang">']
    if fixed_layout:
        out.append('<colgroup>' + ''.join(f'<col style="width:{100 * width / sum(column_widths):.2f}%">' for width in column_widths) + '</colgroup>')
    row_spans, skipped = _vertical_merges(tbl)
    for row_element in tbl.iterfind(qn('w:tr')):
        out.append('<tr>')
        for cell_element in row_element.iterfind(qn('w:tc')):
            if cell_element in skipped:
                continue
            span_element = cell_element.find(f'{qn("w:tcPr")}/{qn("w:gridSpan")}')
            span = int(_number(span_element.get(qn('w:val'))) or 1) if span_element is not None else 1
            inner = ''.join(''.join(html_part for html_part, _ in _paragraph_html(child, has_grid, part)) if child.tag == _P else _table_html(child, part) for child in cell_element if child.tag in (_P, _TBL))
            attributes = (f' colspan="{span}"' if span > 1 else '') + (f' rowspan="{row_spans[cell_element]}"' if row_spans.get(cell_element, 1) > 1 else '') + _cell_style(cell_element)
            out.append(f'<td{attributes}>{inner}</td>')
        out.append('</tr>')
    return ''.join(out) + '</table>'


def _vmerge(tc):
    merge_element = tc.find(f'{qn("w:tcPr")}/{qn("w:vMerge")}')
    return None if merge_element is None else merge_element.get(qn('w:val'), 'continue')


def _vertical_merges(tbl):
    """Gộp ô dọc (w:vMerge — tiêu đề bảng Mẫu số 15a): ({ô restart: số dòng gộp}, {ô continue — không vẽ}). Ba mẫu đơn không có."""
    if tbl.find(f'.//{qn("w:vMerge")}') is None:
        return {}, set()
    grid = []                                   # mỗi dòng: [(ô, cột lưới đầu)]
    for row_element in tbl.iterfind(qn('w:tr')):
        column, row = 0, []
        for cell_element in row_element.iterfind(qn('w:tc')):
            row.append((cell_element, column))
            span_element = cell_element.find(f'{qn("w:tcPr")}/{qn("w:gridSpan")}')
            column += int(_number(span_element.get(qn('w:val'))) or 1) if span_element is not None else 1
        grid.append(row)
    row_spans, skipped = {}, set()
    for row_index, row in enumerate(grid):
        for cell_element, column in row:
            if _vmerge(cell_element) != 'restart':
                continue
            span = 1
            for later_rows in grid[row_index + 1:]:
                candidate = next((later_cell for later_cell, later_column in later_rows if later_column == column), None)
                if candidate is None or _vmerge(candidate) != 'continue':
                    break
                skipped.add(candidate)
                span += 1
            row_spans[cell_element] = span
    return row_spans, skipped


def _margins_mm(section):
    """Lề trang của mẫu (mm): {'top', 'right', 'bottom', 'left'}; thiếu → 20 mm."""
    return {side: round(getattr(section, f'{side}_margin').mm, 1) if getattr(section, f'{side}_margin') is not None else 20.0
            for side in ('top', 'right', 'bottom', 'left')}


# Lề giấy là padding của tờ, box-decoration-break: clone để trang giấy nào của tờ (bảng thửa dài sang trang) cũng có lề trên / dưới;
# @page lề 0 nên trình duyệt không còn chỗ in đầu / chân trang (ngày, địa chỉ trang).
_CSS = """
@page { size: A4; margin: 0; }
@page ngang { size: A4 landscape; margin: 0; }
html { background: #ececec; }
body { margin: 0; padding: 12px 0; font-family: Cambria, 'Times New Roman', serif; font-size: 11pt; color: #000; }
.to { box-sizing: border-box; width: 210mm; min-height: 297mm; margin: 0 auto 12px; padding: TRENmm PHAImm DUOImm TRAImm;
      background: #fff; box-shadow: 0 1px 3px rgba(0, 0, 0, .18); -webkit-box-decoration-break: clone; box-decoration-break: clone; }
.to:last-child { margin-bottom: 0; }
.to:not(.an) { margin-bottom: 0; }
.to.an { display: none; }
.to.ngang { width: 297mm; min-height: 210mm; page: ngang; }
html.trong-trang { cursor: grab; -webkit-user-select: none; user-select: none; }
html.dang-keo, html.dang-keo * { cursor: grabbing !important; }
#lat { position: fixed; left: 50%; bottom: 10px; transform: translateX(-50%); z-index: 5; display: flex; align-items: center; gap: 2px;
       padding: 3px; border-radius: 999px; background: rgba(32, 33, 36, .82); color: #fff; font: 13px/1 system-ui, sans-serif;
       user-select: none; }
#lat[hidden] { display: none; }
#lat button { width: 30px; height: 28px; border: 0; border-radius: 999px; background: transparent; color: #fff; font-size: 20px;
              line-height: 1; cursor: pointer; }
#lat button:hover:not(:disabled) { background: rgba(255, 255, 255, .18); }
#lat button:disabled { opacity: .35; cursor: default; }
#lat-so { min-width: 46px; text-align: center; font-variant-numeric: tabular-nums; }
#khung { overflow: hidden; }
#giay { width: 210mm; transform-origin: 0 0; }
p { margin: 0; white-space: pre-wrap; overflow-wrap: break-word; }
.bang { width: 100%; border-collapse: collapse; }
.bang td { padding: 0 5.4pt; vertical-align: top; }
.bang tr { break-inside: avoid; }
.luoi td { border: 0.5pt solid #000; }
@media print {
  html, body { background: #fff; padding: 0; }
  #khung { height: auto !important; overflow: visible; }
  #giay { width: auto !important; margin: 0 !important; transform: none !important; }
  .to { width: auto; min-height: 0; margin: 0; box-shadow: none; }
  .to + .to { break-before: page; }
  .to.ngang { width: auto; min-height: 0; }
  .to.an { display: block !important; }
  #lat { display: none !important; }
}
"""
# Giãn dòng tối thiểu (CSS line-height theo cỡ chữ): bảng thửa giãn 1 dòng (Table Grid) mà để 1 thì dấu tiếng Việt hai dòng chạm nhau.
# Không nhân theo chiều cao dòng của phông như Word / LibreOffice (Cambria ≈ 1,17 cỡ chữ): LibreOffice dựng mẫu đất ở thành 2 trang,
# trang 2 chỉ còn khối ký — in từ trang này thì đơn một thửa vừa một trang A4, còn chỗ ký.
_MIN_LINE_HEIGHT = 1.2

# Xem trước kiểu xem trước bản in của Word: thu nhỏ tờ A4 vừa bề rộng khung (transform: scale, gốc góc trái — gốc giữa tờ thì tờ rộng
# hơn khung bị lệch phải, mất mép phải), lề trái tính để tờ nằm giữa nền xám, và đặt chiều cao #khung đúng bằng phần đã thu nhỏ — st.iframe
# height="content" đo chiều cao tài liệu: thu bằng CSS zoom (bản trước 10/11/2026) thì Streamlit vẫn đo chiều cao chưa thu nhỏ, khung dư
# một khoảng xám dưới tờ cuối (người dùng: "fix UI phần thừa này"). In thì bỏ thu nhỏ (CSS @media print). auto_print: mở hộp in khi nạp xong.
# Vừa một trang (vuaTrang, như "Fit to page" của hộp in): tờ dư ≤ 18% chiều cao vùng chữ (thiếu phông Cambria nên chữ thay thế dài hơn;
# đơn có chữ ký) thì thu cả nội dung tờ (.noi, CSS zoom — bố cục thu đều, xuống dòng giữ nguyên) cho vừa một trang A4, cả khi in / tạo
# PDF; tờ dư nhiều hơn (bảng thửa nhiều trang) giữ nguyên, sang trang như cũ.
# Lật từng trang (người dùng 10/11/2026: "phần preview cho kiểu next qua trang sau nhé, ko phải kéo xuống, cho dùng mũi tên trên bàn phím
# ấn trước sau"): trong trang Nhập đơn (có frameElement) chỉ hiện một tờ (.an ẩn các tờ khác); khung có thuộc tính data-vua-khung
# (PrintFrame vua-khung của trang Vue: khung cao kín cột xem trước, không đo theo nội dung) thì thu tờ vừa trọn khung (cả bề cao), không
# có thì vừa bề rộng; chừa thanh lật trang ‹ n / N › nổi ở đáy; phím ← → ↑ ↓ PageUp PageDown
# khi bấm vào bản xem trước (trang cha chuyển ← → PageUp PageDown khi con trỏ không ở ô nhập — nhap_don/bo-cuc.ts huongLat); trang đang xem nhớ
# sessionStorage 'gtdd_nd_trang' (gõ vào form, khung vẽ lại vẫn ở trang đó). Kéo bằng chuột (người dùng 11/11/2026: "ấn chuột vào k drag
# đc"): bấm giữ chuột trái kéo để di tờ khi phóng to (con trỏ bàn tay, setPointerCapture — kéo ra ngoài khung vẫn theo); tờ vừa khung thì
# kéo ngang > 60 px lật trang như vuốt; trong trang không chọn chữ của tờ (user-select none). In / PDF / khung tự in (không frameElement hoặc auto_print):
# đủ mọi tờ, không có thanh (CSS @media print).
# Phóng to / thu nhỏ (người dùng 10/11/2026: "cho phép zoom in out cái preview đơn"): mức z nhân với mức vừa khung, 0,5–3, nhớ
# localStorage 'gtdd_nd_zoom' (khung srcdoc cùng origin với trang); lăn chuột trong khung, có hay không Ctrl/⌘ (chụm hai ngón trên bàn
# di chuột; người dùng 11/11/2026: lăn thường cũng phóng, như khung ảnh Rà soát OCR — tờ di bằng kéo chuột, không cần lăn để cuộn) —
# mức đổi theo deltaY (× e^(−0,003·deltaY), kẹp ±50: bàn di chuột gửi nhiều sự kiện deltaY nhỏ, nấc chuột ~100; bản đầu nhân 1,1 mỗi
# sự kiện nên chụm hai ngón phóng quá nhanh — người dùng 10/11/2026), vẽ lại theo requestAnimationFrame. Chỉ lăn chuột: cụm nút − % +
# của trang (gọi window.ndZoom) đã bỏ 18/11/2026 (người dùng: "không cần hiển thị cái thu nhỏ phóng to này, lăn chuột là được rồi").
# Tờ rộng / cao hơn khung: #khung rộng / cao theo tờ, khung cuộn bên trong (kéo chuột để di).
# Tờ khổ ngang (.to.ngang — trang Mẫu số 15a của đơn chung quyền, 27/11/2026): thu / vừa khung theo cỡ 297 × 210 mm của tờ đang xem
# (coTo); in / PDF: tờ đó in trên trang A4 ngang (@page ngang), các tờ khác A4 dọc như cũ.
_JS = """(function () {
  var A4 = 210 * 96 / 25.4, A4C = 297 * 96 / 25.4, LAT = 44, k = document.getElementById('khung'), g = document.getElementById('giay'),
      to = [].slice.call(document.querySelectorAll('.to')), z = 1, i = 0, fe = null;
  function coTo(t) { return t && t.classList.contains('ngang') ? [A4C, A4] : [A4, A4C]; }
  try { fe = __TU_IN__ ? null : window.frameElement; } catch (e) {}
  try { z = parseFloat(localStorage.getItem('gtdd_nd_zoom')) || 1; } catch (e) {}
  try { i = parseInt(sessionStorage.getItem('gtdd_nd_trang'), 10) || 0; } catch (e) {}
  function vuaTrang() {
    [].forEach.call(document.querySelectorAll('.to > .noi'), function (n) {
      var cs = getComputedStyle(n.parentNode), co = coTo(n.parentNode)[1] - parseFloat(cs.paddingTop) - parseFloat(cs.paddingBottom) - 2;
      n.style.zoom = '';
      var h = n.offsetHeight;
      if (h > co && h < co * 1.18) n.style.zoom = (co / h).toFixed(4);
    });
  }
  function caoKhung() {
    return fe && fe.hasAttribute('data-vua-khung') ? window.innerHeight - 1 : 0;      // − 1: #khung làm tròn lên, khỏi thanh cuộn thừa
  }
  function trang() {
    var n = to.length, lat = document.getElementById('lat');
    i = Math.max(0, Math.min(n - 1, i));
    to.forEach(function (t, j) { t.classList.toggle('an', !!fe && j !== i); });
    lat.hidden = !fe || n < 2;
    document.getElementById('lat-so').textContent = (i + 1) + ' / ' + n;
    document.getElementById('lat-truoc').disabled = i === 0;
    document.getElementById('lat-sau').disabled = i === n - 1;
    try { sessionStorage.setItem('gtdd_nd_trang', i); } catch (e) {}
  }
  function vua() {
    var H = caoKhung(), c = fe ? coTo(to[i]) : [to.reduce(function (m, t) { return Math.max(m, coTo(t)[0]); }, A4), A4C];
    var w = document.documentElement.clientWidth, h = H || window.innerHeight,
        rong = (w - 24) / c[0], cao = (h - 24 - (fe && to.length > 1 ? LAT : 0)) / c[1],
        s = (H ? Math.min(rong, cao) : Math.min(1, rong)) * z;
    g.style.width = c[0] === A4 ? '' : c[0] + 'px';
    g.style.transform = 'scale(' + s + ')';
    g.style.marginLeft = Math.max(12, (w - c[0] * s) / 2) + 'px';
    k.style.width = c[0] * s + 24 > w ? Math.ceil(c[0] * s + 24) + 'px' : '';
    k.style.height = Math.ceil(g.offsetHeight * s) + 'px';
  }
  window.ndTrang = function (d) { var cu = i; i += d; trang(); if (i !== cu) { vua(); window.scrollTo(0, 0); } };
  document.getElementById('lat-truoc').addEventListener('click', function () { window.ndTrang(-1); });
  document.getElementById('lat-sau').addEventListener('click', function () { window.ndTrang(1); });
  document.addEventListener('keydown', function (e) {
    var d = { ArrowLeft: -1, ArrowUp: -1, PageUp: -1, ArrowRight: 1, ArrowDown: 1, PageDown: 1 }[e.key];
    if (!d || !fe || e.altKey || e.ctrlKey || e.metaKey) return;
    e.preventDefault(); window.ndTrang(d);
  });
  var keo = null;
  function cuonDuoc() {
    var de = document.documentElement;
    return de.scrollWidth > de.clientWidth + 1 || de.scrollHeight > de.clientHeight + 1;
  }
  document.addEventListener('pointerdown', function (e) {
    if (!fe || e.button !== 0 || e.pointerType === 'touch' || (e.target.closest && e.target.closest('#lat'))) return;
    keo = { id: e.pointerId, x: e.clientX, y: e.clientY, sx: window.scrollX, sy: window.scrollY, di: false };
    try { document.documentElement.setPointerCapture(e.pointerId); } catch (e2) {}
    e.preventDefault();
  });
  document.addEventListener('pointermove', function (e) {
    if (!keo || e.pointerId !== keo.id) return;
    var dx = e.clientX - keo.x, dy = e.clientY - keo.y;
    if (!keo.di && Math.abs(dx) + Math.abs(dy) > 3) { keo.di = true; document.documentElement.classList.add('dang-keo'); }
    if (keo.di && cuonDuoc()) window.scrollTo(keo.sx - dx, keo.sy - dy);
  });
  function tha(e) {
    if (!keo || (e && e.pointerId !== keo.id)) return;
    var k = keo;
    keo = null;
    document.documentElement.classList.remove('dang-keo');
    if (e && k.di && !cuonDuoc() && Math.abs(e.clientX - k.x) > 60) window.ndTrang(e.clientX < k.x ? 1 : -1);
  }
  document.addEventListener('pointerup', tha);
  document.addEventListener('pointercancel', tha);
  window.addEventListener('blur', function () { tha(null); });
  var hen = 0;
  document.addEventListener('wheel', function (e) {
    e.preventDefault();
    var dy = e.deltaMode === 1 ? e.deltaY * 16 : e.deltaY;
    z = Math.min(3, Math.max(0.5, z * Math.exp(-Math.max(-50, Math.min(50, dy)) * 0.003)));
    if (hen) return;
    hen = requestAnimationFrame(function () {
      hen = 0; vua();
      try { localStorage.setItem('gtdd_nd_zoom', z); } catch (e2) {}
    });
  }, { passive: false });
  if (fe) document.documentElement.classList.add('trong-trang');
  vuaTrang(); trang(); vua(); window.addEventListener('resize', vua);
  __IN__
})();"""
_PRINT_JS = "window.addEventListener('load', function () { setTimeout(function () { window.focus(); window.print(); }, 150); });"


@loi_rust_tep.choose_html()
def form_html(doc, title='Đơn đăng ký đất đai', auto_print=False, font=None):
    """Trang HTML đầy đủ của đơn đã điền: mỗi trang giấy một tờ A4 (ngắt trang của mẫu — mẫu nhiều thửa: trang đơn + trang Danh sách
    các thửa đất), lề theo mẫu. Phần (section) sau của tài liệu (trang 15a khổ ngang) bắt đầu tờ mới: khổ ngang → tờ lớp
    "ngang", lề khác phần đầu → padding riêng của tờ. Mọi chữ đi qua html.escape (tên người gõ trên trang). auto_print=True: tự mở hộp in khi nạp xong. font: phông
    chữ thay Cambria của đơn (Thông báo kết quả đăng ký dựng bằng Times New Roman — create_notice)."""
    pages, page_sections = [[]], [0]                      # cua: phần (section, thứ tự trong doc.sections) của từng tờ
    section_index = 0

    def new_page():
        pages.append([])
        page_sections.append(section_index)
    for element in doc.element.body.iterchildren():
        if element.tag == _P:
            ends_section = element.find(f'{qn("w:pPr")}/{qn("w:sectPr")}') is not None      # đoạn cuối một phần (trang 15a khổ ngang — create_form)
            if element.find(f'{qn("w:pPr")}/{qn("w:pageBreakBefore")}') is not None and pages[-1]:
                new_page()
            if not ends_section or ''.join(element.itertext()).strip() or element.find('.//' + qn('w:drawing')) is not None:
                segments = _paragraph_html(element, part=doc.part)
                for index, (segment_html, has_text) in enumerate(segments):
                    if index:
                        new_page()
                    if index or has_text or len(segments) == 1:     # phần trống trước chỗ ngắt trang: Word không vẽ dòng nào ở trang đó
                        pages[-1].append(segment_html)
            if ends_section:                                 # phần sau luôn sang trang (_end_section); đoạn trống mang ngắt phần không vẽ
                section_index += 1
                new_page()
        elif element.tag == _TBL:
            pages[-1].append(_table_html(element, doc.part))
    margins = _margins_mm(doc.sections[0])
    css = _CSS if not font else _CSS.replace("font-family: Cambria, 'Times New Roman', serif", f"font-family: '{font}', serif")
    css = (css.replace('TREN', f'{margins["top"]:g}').replace('DUOI', f'{margins["bottom"]:g}').replace('PHAI', f'{margins["right"]:g}')
           .replace('TRAI', f'{margins["left"]:g}'))
    sections = list(doc.sections)

    def page_open_tag(section_number):
        """Thẻ mở của tờ thuộc phần k: phần đầu như cũ; phần khổ ngang → lớp ngang; lề khác phần đầu → padding riêng."""
        if not section_number or section_number >= len(sections):
            return '<div class="to">'
        section = sections[section_number]
        class_suffix = ' ngang' if (section.page_width or 0) > (section.page_height or 0) else ''
        section_margins = _margins_mm(section)
        style = f' style="padding:{section_margins["top"]:g}mm {section_margins["right"]:g}mm {section_margins["bottom"]:g}mm {section_margins["left"]:g}mm"' if section_margins != margins else ''
        return f'<div class="to{class_suffix}"{style}>'
    pages_html = ''.join(f'{page_open_tag(section_number)}<div class="noi">{"".join(page_parts)}</div></div>' for page_parts, section_number in zip(pages, page_sections) if page_parts)
    js = _JS.replace('__IN__', _PRINT_JS if auto_print else '').replace('__TU_IN__', 'true' if auto_print else 'false')
    return (f'<!doctype html><html lang="vi"><head><meta charset="utf-8"><title>{html.escape(title)}</title>'
            f'<style>{css}</style></head><body><div id="khung"><div id="giay">{pages_html}</div></div>'
            '<div id="lat" hidden><button type="button" id="lat-truoc" aria-label="Trang trước" title="Trang trước (←)">‹</button>'
            '<span id="lat-so"></span><button type="button" id="lat-sau" aria-label="Trang sau" title="Trang sau (→)">›</button></div>'
            f'<script>{js}</script></body></html>')


# ---------------------------------------------------------------------------------------------------------------------------------
# PDF (in HTML bằng trình duyệt không giao diện) và lưu vào hồ sơ quét
# ---------------------------------------------------------------------------------------------------------------------------------
BROWSER_PATHS = [
    r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',      # Windows 10/11 luôn có Edge
    r'C:\Program Files\Microsoft\Edge\Application\msedge.exe',
    r'C:\Program Files\Google\Chrome\Application\chrome.exe',
    r'C:\Program Files (x86)\Google\Chrome\Application\chrome.exe',
    '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
    '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
    '/Applications/Chromium.app/Contents/MacOS/Chromium',
]


class PdfError(RuntimeError):
    """Không tạo được PDF (không có trình duyệt, trình duyệt lỗi / quá giờ)."""


def find_browser():
    for candidate in BROWSER_PATHS:
        if Path(candidate).is_file():
            return candidate
    for name in ('msedge', 'google-chrome', 'google-chrome-stable', 'chromium', 'chromium-browser', 'chrome'):
        found = shutil.which(name)
        if found:
            return found
    return None


# Linux (máy chủ trung tâm, dịch vụ chạy bằng người dùng riêng banin): sandbox của Chromium BẬT (#1033, Walter chốt bảo mật
# chặt 28/12/2026 — bỏ --no-sandbox). Sandbox cần không gian tên người dùng/mount/mạng/pid/uts: đơn vị systemd banin-api /
# banin-cua mở đúng các loại đó (RestrictNamespaces=user mount net pid uts) và cai_trinh_duyet.sh cài profile AppArmor
# banin-chromium cấp quyền userns cho nhị phân Chrome for Testing (Ubuntu 24.04 chặn userns của tiến trình chưa có profile).
# /dev/shm của dịch vụ có thể nhỏ → ghi bộ nhớ chung ra /tmp.
LINUX_EXTRA_ARGS = ['--disable-dev-shm-usage'] if sys.platform.startswith('linux') else []
PDF_WRITE_WAIT_SECONDS = 15                # sau khi lệnh trình duyệt thoát, chờ tối đa bấy nhiêu giây để file PDF ghi xong

# CSP của bản HTML đem in (#1033): JS phải bật (vuaTrang co trang cho vừa tờ) nên
# chặn ở tầng trang — chỉ script/style nội tuyến và ảnh data: của chính form_html, không tải gì từ mạng / file khác. Chỉ chèn lúc
# in (pdf_from_html), không đổi form_html (bản xem trước trên web giữ nguyên từng byte, so với bản Rust).
PRINT_CSP = ("default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; "
          "font-src data:; base-uri 'none'; form-action 'none'")


def _print_html(html_text):
    """HTML của form_html + thẻ meta PRINT_CSP ngay sau <head> (trước <style>/<script> mới có tác dụng). Không có <head> thì đặt
    thẻ lên đầu — trình duyệt vẫn nhận. Đã có CSP thì giữ nguyên, không chèn hai lần."""
    meta_tag = f'<meta http-equiv="Content-Security-Policy" content="{PRINT_CSP}">'
    if 'Content-Security-Policy' in html_text:
        return html_text
    if '<head>' in html_text:
        return html_text.replace('<head>', '<head>' + meta_tag, 1)
    return meta_tag + html_text


def _wait_for_file(path, deadline, interval=0.25, stable_checks=2):
    """Chờ file path có và cỡ đứng yên stable_checks nhịp liền (trình duyệt ghi xong) trước deadline (time.monotonic) → True / False."""
    previous_size, stable_count = -1, 0
    while time.monotonic() < deadline:
        try:
            size = path.stat().st_size
        except OSError:
            size = -1
        if size > 0 and size == previous_size:
            stable_count += 1
            if stable_count >= stable_checks:
                return True
        else:
            stable_count = 0
        previous_size = size
        time.sleep(interval)
    return False


def pdf_from_html(html_text, timeout_seconds=90):
    """HTML của form_html → bytes PDF khổ A4, đúng như bản in từ trình duyệt (CSS @media print). PdfError khi không làm được.
    msedge.exe trên Windows có thể thoát ngay (mã 0) rồi để tiến trình con ghi PDF sau đó ~1 s (đo 11/11/2026: thoát 0,0 s, file có
    sau 1 s) — nên chờ file xuất hiện và ghi xong thay vì kiểm ngay khi lệnh thoát."""
    exe = find_browser()
    if not exe:
        raise PdfError('Không thấy Microsoft Edge / Google Chrome trên máy để tạo PDF — bấm In đơn rồi chọn máy in "Lưu dưới dạng PDF"')
    with tempfile.TemporaryDirectory(prefix='gtdd_don_', ignore_cleanup_errors=True) as temp_dir:   # tiến trình con của trình duyệt còn giữ file
        input_path, output_path = Path(temp_dir) / 'don.html', Path(temp_dir) / 'don.pdf'
        input_path.write_text(_print_html(html_text), encoding='utf-8')
        # cờ tắt mạng nền / đồng bộ / cập nhật thành phần / ping liên kết (#1033): lượt in không cần mạng, cùng danh sách với
        # bản Rust (tuyen_ghi/pdf_in.rs)
        command = [exe, '--headless=new', '--disable-gpu', '--no-first-run', '--no-default-browser-check', '--disable-extensions',
                '--disable-background-networking', '--disable-sync', '--disable-component-update', '--no-pings',
                *LINUX_EXTRA_ARGS, f'--user-data-dir={Path(temp_dir) / "ho_so_trinh_duyet"}', '--no-pdf-header-footer', f'--print-to-pdf={output_path}',
                input_path.as_uri()]
        try:
            subprocess.run(command, capture_output=True, timeout=timeout_seconds, stdin=subprocess.DEVNULL,
                           creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        except subprocess.TimeoutExpired:
            raise PdfError(f'Trình duyệt tạo PDF quá {timeout_seconds} giây — thử lại') from None
        except OSError as e:
            raise PdfError(f'Không chạy được trình duyệt để tạo PDF: {e}') from None
        if not _wait_for_file(output_path, time.monotonic() + PDF_WRITE_WAIT_SECONDS):
            raise PdfError('Trình duyệt không tạo ra file PDF — thử lại, hoặc bấm In đơn rồi chọn "Lưu dưới dạng PDF"')
        return output_path.read_bytes()


def split_pdf(pdf, trailing_pages=1):
    """PDF đơn + CCCD → (bytes PDF các trang đơn, bytes PDF trailing_pages trang cuối — trang CCCD). Không đủ trang → (pdf, None)."""
    from pypdf import PdfReader, PdfWriter
    reader = PdfReader(io.BytesIO(pdf))
    page_count = len(reader.pages)
    if page_count <= trailing_pages:
        return pdf, None
    out = []
    for page_range in (range(page_count - trailing_pages), range(page_count - trailing_pages, page_count)):
        writer = PdfWriter()
        for page_index in page_range:
            writer.add_page(reader.pages[page_index])
        buffer = io.BytesIO()
        writer.write(buffer)
        out.append(buffer.getvalue())
    return out[0], out[1]


def merge_duplex_pdf(files):
    """14/11/2026 (nút In cả ngày, người dùng: "in 2 mặt"): ghép các file PDF theo thứ tự thành một PDF in hai mặt — file lẻ trang thì
    thêm một trang trắng cùng khổ trang cuối, file sau luôn bắt đầu ở mặt trước một tờ giấy mới. → bytes."""
    from pypdf import PdfReader, PdfWriter
    writer = PdfWriter()
    for path in files:
        reader = PdfReader(str(path))
        writer.append(reader)
        if len(reader.pages) % 2:
            page_box = reader.pages[-1].mediabox
            writer.add_blank_page(width=float(page_box.width), height=float(page_box.height))
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def sheet_conversion_hint(table, locality=''):
    """Câu hiện khi rê chuột vào dấu ? cạnh ô "Tờ bản đồ số" (11/11/2026, người dùng: ô ghi tờ cấp 2 nên cần cách quy đổi số tờ của địa
    bàn). table = config.SHEET_CONVERSION[địa bàn] (None → địa bàn chưa có bảng). Mỗi dòng một ý, dòng đầu nói rõ ô ghi tờ hiện hành."""
    lines = ['Ghi số tờ bản đồ địa chính hiện hành (sau sáp nhập, xã 2 cấp) — đúng tờ trong danh sách phân loại Bước 1.']
    if not table:
        lines.append('Địa bàn chưa có bảng quy đổi tờ: tờ cũ giữ nguyên số.')
        return '\n'.join(lines)
    lines.append('Quy đổi từ tờ cũ:')

    def range_text(entry):
        start, end, offset = entry['to_tu'], entry['to_den'], entry.get('cong', 0)
        start_text, end_text = (f'{start}', f'{end}') if end < 9999 else (f'{start}', 'trở lên')
        if not offset:
            return f'tờ {start_text}–{end_text} giữ số' if end < 9999 else f'tờ {start_text} {end_text} giữ số'
        return f'tờ {start_text}–{end_text} cộng {offset} (thành {start + offset}–{end + offset})'
    for entry in table.get('mac_dinh', []):
        lines.append(f'• {range_text(entry)}')
    for entry in table.get('xa_cu', []):
        lines.append(f'• {entry["ten"]} cũ: {range_text(entry)}')
        if entry.get('to_doi_thua'):
            lines.append(f'   (tờ {_number_ranges(entry["to_doi_thua"])} đã đánh lại số thửa — kiểm số thửa trên bản đồ)')
    for hamlet, old_locality in (table.get('thon_xa_cu') or {}).items():
        lines.append(f'• Thôn {hamlet} thuộc {old_locality} cũ.')
    return '\n'.join(lines)


def _number_ranges(numbers):
    """[130, 131, 132, 138, 147] → '130–132, 138, 147'."""
    numbers = sorted(set(int(value) for value in numbers))
    parts, start = [], 0
    while start < len(numbers):
        end = start
        while end + 1 < len(numbers) and numbers[end + 1] == numbers[end] + 1:
            end += 1
        parts.append(f'{numbers[start]}–{numbers[end]}' if end > start + 1 else (f'{numbers[start]}, {numbers[end]}' if end == start + 1 else f'{numbers[start]}'))
        start = end + 1
    return ', '.join(parts)


def dossier_code(form_kind, form_data, commune_code):
    """Mã hồ sơ đơn ĐKĐĐ chưa có GCN: CHUACOGIAY_<mã xã>_<tờ>_<thửa> của thửa (mẫu nhiều thửa: thửa đầu bảng) — như ocr/don_dkdd.dossier_code.
    Thiếu mã xã / tờ / thửa → ''."""
    from ocr import don_dkdd
    if form_kind == 'nnN':
        parcels = entered_parcels(form_data)
        sheet, parcel = (_compact(parcels[0].get('to')), _compact(parcels[0].get('thua'))) if parcels else ('', '')
    else:
        sheet, parcel = _compact(form_data.get('to')), _compact(form_data.get('thua'))
    return don_dkdd.dossier_code(commune_code, sheet, parcel) if commune_code and sheet and parcel else ''


def save_dossier(form_pdf, id_card_pdf, code, hamlet, locality_config):
    """Ghi "<Mã> - GCN.pdf" (đơn đã ký) + "<Mã> - GT.pdf" (CCCD) vào dau_vao/bieu_mau_da_ky/<thôn>/<Mã>/ — thư mục Bước 4 chế độ OCR
    đơn ĐKĐĐ (--loai ddk, config.dkdd_source_folder) đọc; KHÔNG vào ho_so_quet/ (11/11/2026: ghi nhầm vào đó thì hồ sơ không vào phiên
    ddk_<thôn>, Bước 4 thường lại nhận là GCN). → đường dẫn tương đối với thư mục địa bàn. Trùng mã (thư mục đã có trong thôn, mã đã OCR)
    → ValueError lý do — may_chu/chuyen.kiem_trung(ddk=True). Dựng trọn trong thư mục tạm cạnh đích rồi đổi tên một lần: Bước 4 đang
    chạy không thấy hồ sơ dở."""
    from may_chu import chuyen
    from ocr import ingest
    reason = chuyen.check_center(code, hamlet, locality_config, dkdd=True)
    if reason:
        raise ValueError(reason)
    folder_name = ingest.dossier_folder_name(config.nfc(code))
    target = config.dkdd_source_folder(hamlet, locality_config['INPUT_SIGNED_FORMS']) / folder_name
    target.parent.mkdir(parents=True, exist_ok=True)
    temp_target = target.parent / f'.{folder_name}.dang_luu'
    shutil.rmtree(temp_target, ignore_errors=True)
    temp_target.mkdir()
    try:
        (temp_target / f'{folder_name} - GCN.pdf').write_bytes(form_pdf)
        if id_card_pdf:
            (temp_target / f'{folder_name} - GT.pdf').write_bytes(id_card_pdf)
        if target.exists():
            raise ValueError(f'Thư mục "{folder_name}" vừa xuất hiện trong thôn {hamlet} — kiểm lại')
        temp_target.rename(target)
    finally:
        shutil.rmtree(temp_target, ignore_errors=True)
    locality_root = locality_config.get('LOCALITY_DIR')
    return str(target.relative_to(locality_root)).replace('\\', '/') if locality_root else str(target)


def save_id_card(id_card_pdf, code, hamlet, locality_config):
    """Bổ sung "<Mã> - GT.pdf" (CCCD) vào hồ sơ đã lưu thiếu GT trong dau_vao/bieu_mau_da_ky/<thôn>/<Mã>/ (11/11/2026: lưu không có thẻ
    rồi bổ sung sau). Ghi tạm rồi os.replace; thư mục chưa có / đã có GT → FileExistsError / FileNotFoundError. → đường dẫn tương đối."""
    import os
    from ocr import ingest
    folder_name = ingest.dossier_folder_name(config.nfc(code))
    target = config.dkdd_source_folder(hamlet, locality_config['INPUT_SIGNED_FORMS']) / folder_name
    if not target.is_dir():
        raise FileNotFoundError(f'Chưa có thư mục hồ sơ {folder_name} trong thôn {hamlet}')
    target_file = target / f'{folder_name} - GT.pdf'
    if target_file.exists():
        raise FileExistsError(f'Hồ sơ {folder_name} đã có file CCCD')
    temp_file = target / f'.{target_file.name}.part'
    temp_file.write_bytes(id_card_pdf)
    os.replace(temp_file, target_file)
    locality_root = locality_config.get('LOCALITY_DIR')
    return str(target_file.relative_to(locality_root)).replace('\\', '/') if locality_root else str(target_file)
