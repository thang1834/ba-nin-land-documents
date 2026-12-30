"""Ô form của trang Nhập đơn đăng ký → dữ liệu cho don_dang_ky.create_form / create_notice — một chỗ cho cả hai máy chủ (16/11/2026):
máy chủ giao diện 8501 (ui/api/routers/nhap_don.py) và máy chủ trung tâm cho bản web (trung_tam/routers/nhap_don.py). Lỗi ô nhập →
LoiForm(field, message) — mỗi máy chủ đổi thành lỗi 422 `du_lieu_sai` của mình."""

import re
import unicodedata
from datetime import date
from typing import Annotated, Literal

from pydantic import AliasChoices, BaseModel, Field, StringConstraints

from core import don_dang_ky as DD

CONTROL_RE = re.compile('[\x00-\x08\x0b-\x1f\x7f\ud800-\udfff\ufffe\uffff]')     # cả surrogate lẻ, U+FFFE / U+FFFF (dán từ nơi khác)
Text = Annotated[str, StringConstraints(max_length=500)]
MAX_CO_OWNERS = 50                       # dòng Mẫu số 15a tối đa — trang: don.ts SO_THANH_VIEN_TOI_DA (cùng số)


NO_SIGNATURE_WARNING = 'Chưa có chữ ký từ điện thoại — "<Mã> - GCN.pdf" là đơn chưa ký (in ra ký tay, hoặc ký trên điện thoại rồi lưu).'
NO_ID_CARD_WARNING = ('Chưa có ảnh CCCD — hồ sơ lưu không có "<Mã> - GT.pdf", dòng báo cáo thiếu ngày sinh / giới tính (Bước 5 xếp Chưa đạt chuẩn): '
                'chụp bằng điện thoại hoặc chọn file ảnh / PDF thẻ ở trên, hoặc lưu rồi bổ sung sau.')
ONE_ID_CARD_SIDE_WARNING = 'Mới có một mặt thẻ CCCD — nên nạp đủ hai mặt.'


class FormError(ValueError):
    """Ô nhập sai: field (tên ô, như đường dẫn trong thân JSON) + câu cho người dùng."""

    def __init__(self, field, message):
        super().__init__(message)
        self.field = field


class ParcelInput(BaseModel):
    thua: Text = ''
    to: Text = ''
    dia_chi: Text = ''
    dien_tich: Text = ''
    loai_dat: Text = ''
    thoi_han: Text = ''
    nguon_goc: Text = ''


class CoOwnerInput(BaseModel):
    """Một dòng bảng Mẫu số 15a — người sử dụng chung thửa đất (27/11/2026): cột (2)–(8) của mẫu (DD.CO_OWNER_FIELDS)."""
    ho_ten: Text = ''
    nam_sinh: Text = ''
    loai_giay_to: Text = ''
    so_giay_to: Text = ''
    ngay_cap: Text = ''
    noi_cap: Text = ''
    dia_chi: Text = ''


class FormData(BaseModel):
    ho_ten: Text = ''
    nam_sinh: Text = ''                          # PL01 (2): in sau họ tên (16/11/2026)
    cccd: Text = ''
    dia_chi: Text = ''
    dien_thoai: Text = ''
    email: Text = ''
    giay_to: list[Text] = Field(default_factory=lambda: ['CCCD', '', ''], max_length=3)
    thua: Text = ''
    to: Text = ''
    dia_chi_thua: Text = ''
    dien_tich: Text = ''
    dt_chung: Text = ''                          # diện tích sử dụng chung — riêng = tổng − chung (PL01, 16/11/2026)
    loai_dat: Text = ''
    thoi_diem: Text = ''                         # kiểu Chỉ năm: chữ tự do ("1993", "trước 1980")
    thoi_diem_ngay: str = ''                    # kiểu Ngày tháng năm: ISO yyyy-mm-dd → đơn in dd/mm/yyyy (PR #138)
    thoi_han: Text = ''
    nguon_goc: Text = ''
    cac_thua: list[ParcelInput] = Field(default_factory=list, max_length=300)
    chung_quyen: list[CoOwnerInput] | None = Field(None, max_length=MAX_CO_OWNERS)   # None: không chung quyền; danh sách → đơn kèm trang Mẫu số 15a


class NoticeInput(BaseModel):
    """Ô riêng của Thông báo kết quả đăng ký đất đai (16/11/2026) — DD.create_notice."""
    so: Text = ''
    ngay: str = Field('', max_length=10)        # ISO yyyy-mm-dd; '' = hôm nay
    ngay_dk: str = Field('', max_length=10)     # ngày đăng ký (dd/mm/yyyy — ngày đơn đã lưu) trong nội dung xác nhận mặc định
    xac_nhan: str = Field('', max_length=3000)
    noi_nhan: str = Field('', max_length=1000)


class SheetParcel(BaseModel):
    to: Text = ''
    thua: Text = ''


class ParcelLookup(BaseModel):
    thua: list[SheetParcel] = Field(default_factory=list, max_length=300)


class FormBody(BaseModel):
    mau: str
    du_lieu: FormData
    documents: Literal['don', 'tb'] = Field('don', validation_alias=AliasChoices('giay', 'documents'))  # khóa JSON giữ 'giay' (giao diện/Rust); xem trước / Word / PDF: đơn hay Thông báo; Lưu luôn là đơn
    tb: NoticeInput = Field(default_factory=NoticeInput)


def clean(value):
    """Ký tự XML không nhận (điều khiển, surrogate lẻ, U+FFFE / U+FFFF — dán từ nơi khác) → dấu cách: lõi / lxml sẽ báo nhầm "mẫu
    hỏng" (B22)."""
    return CONTROL_RE.sub(' ', value)


def prepare(body: FormBody):
    """Thân yêu cầu → (mã mẫu, dict du_lieu đúng khóa create_form nhận). Mẫu ngoài danh sách / ngày sai / chữ có {{ }} → LoiForm."""
    if body.mau not in DD.FORM_TYPES:
        raise FormError('mau', 'Mẫu đơn không có trong danh sách — tải lại trang (F5) rồi chọn lại.')
    data = body.du_lieu.model_dump()
    for key, value in list(data.items()):
        if isinstance(value, str):
            data[key] = clean(value)
    data['giay_to'] = [clean(item) for item in data['giay_to']]
    data['cac_thua'] = [{key: clean(value) for key, value in parcel.items()} for parcel in data['cac_thua']]
    if data['chung_quyen'] is not None:
        data['chung_quyen'] = [{key: clean(value) for key, value in member.items()} for member in data['chung_quyen']]
    texts = [value for value in data.values() if isinstance(value, str)] + data['giay_to'] + [value for parcel in data['cac_thua'] for value in parcel.values()]
    texts += [value for member in data['chung_quyen'] or () for value in member.values()]
    if any('{{' in value or '}}' in value for value in texts):
        raise FormError('du_lieu', 'Chữ gõ không được có "{{" hoặc "}}" (trùng ô giữ chỗ của mẫu Word) — sửa lại ô đó.')
    exact_date = data.pop('thoi_diem_ngay')
    if exact_date:
        try:
            parsed_date = date.fromisoformat(exact_date)
        except ValueError:
            raise FormError('thoi_diem_ngay', 'Ngày sử dụng từ thời điểm không hợp lệ — chọn lại ngày.') from None
        if not date(1900, 1, 1) <= parsed_date <= DD.today():
            raise FormError('thoi_diem_ngay', 'Ngày sử dụng từ thời điểm phải từ 01/01/1900 tới hôm nay.')
        data['thoi_diem'] = parsed_date                     # don_dang_ky._start_date_text: date → dd/mm/yyyy
    if body.mau == 'nnN':
        for key in ('thua', 'to', 'dia_chi_thua', 'dien_tich', 'dt_chung', 'loai_dat', 'thoi_diem', 'thoi_han', 'nguon_goc'):
            data.pop(key)
    else:
        data.pop('cac_thua')
    return body.mau, data


def image_warnings(images):
    """Câu nhắc của hộp Lưu theo ảnh đã có ({loại: có?} — chu_ky, truoc, sau): đơn chưa ký, chưa có / mới một mặt thẻ CCCD."""
    warnings = []
    if not images.get('chu_ky'):
        warnings.append(NO_SIGNATURE_WARNING)
    if not (images.get('truoc') or images.get('sau')):
        warnings.append(NO_ID_CARD_WARNING)
    elif not (images.get('truoc') and images.get('sau')):
        warnings.append(ONE_ID_CARD_SIDE_WARNING)
    return warnings


def attach_images(data, images):
    """Chữ ký + hai mặt thẻ (nếu có) vào du_lieu của create_form: chèn chữ ký, thêm trang CCCD. anh: {loại: bytes} của phiên đơn."""
    if images:
        data.update(chu_ky=images.get('chu_ky'), anh_cccd=(images.get('truoc'), images.get('sau')))
    return data


# thẻ CCCD từ PDF: dời sang core/the_pdf (28/11/2026 — mô-đun nhẹ cho tiến trình con giải mã của máy chủ trung tâm), re-export ở đây
from core.the_pdf import CARD_RATIO_RANGE, card_images_from_gt_pdf, first_page_png  # noqa: E402, F401


def session_status(summary, is_open):
    """Trạng thái phiên đơn gửi trang (may_chu/don.gon + đang là đơn đang mở? + đủ để lưu? + có ảnh mặt trước mà chưa đọc được họ tên /
    số CCCD — trang nhắc gõ tay / chụp lại)."""
    images, identity = summary['anh'], summary['cccd']
    return {**summary, 'dang_mo': is_open, 'du': all(key in images for key in ('chu_ky', 'truoc', 'sau')),
            'co_cccd': 'truoc' in images or 'sau' in images, 'chua_doc': 'truoc' in images and not (identity['so'] or identity['ho_ten'])}


def form_area_text(value):
    """Diện tích Bước 1 ("1436.3", "300.0", "1.436,3") → chữ gõ trên đơn: dấu phẩy thập phân, bỏ ".0" ("1436,3", "300"); không phải số →
    giữ nguyên."""
    text = str(value or '').strip()
    try:
        number = float(text.replace('.', '').replace(',', '.') if text.count('.') > 1 or (',' in text and '.' in text and text.find('.') < text.find(','))
                  else text.replace(',', '.'))
    except ValueError:
        return text
    return (f'{number:.4f}'.rstrip('0').rstrip('.') or '0').replace('.', ',')


def parcel_lookup(step1, has_step1, items):
    """Tờ / thửa đang gõ (ds: [ToThua]) tra trong danh sách phân loại Bước 1 đã gộp `gd1` ({Mã tờ-thửa chuẩn hóa: dòng}) → [{'to',
    'thua' (như gửi), 'co' (True / False / None — thiếu tờ hay thửa, hoặc không có Bước 1), 'tdp', 'sheet', 'chu' (Tên chủ, không có thì
    Thông tin chủ), 'dien_tich' (như gõ trên đơn), 'loai_dat' (mã Bước 1)}] — 8501 (POST /api/nhap-don/thua) và máy chủ trung tâm."""
    from core import ban_do as BD
    results = []
    for item in items:
        code = BD.parcel_key(clean(item.to), clean(item.thua)) if has_step1 else ''
        record = step1.get(code) if code else None
        fields = record or {}
        results.append({'to': item.to, 'thua': item.thua, 'co': (record is not None) if code else None, 'tdp': fields.get('TDP', ''),
                    'sheet': fields.get('Sheet nguồn', ''), 'chu': fields.get('Tên chủ') or fields.get('Thông tin chủ', ''),
                    'dien_tich': form_area_text(fields.get('Diện tích', '')), 'loai_dat': fields.get('Mã loại đất', '')})
    return results


def notice_data(body: FormBody):
    """Ô Thông báo trong thân → dict của DD.create_notice (ngày ISO → date; chữ qua sach). Ngày sai → LoiForm."""
    notice = {key: clean(value) for key, value in body.tb.model_dump().items()}
    try:
        notice['ngay'] = date.fromisoformat(notice['ngay']) if notice['ngay'] else None
    except ValueError:
        raise FormError('tb.ngay', 'Ngày thông báo không hợp lệ — chọn lại ngày.') from None
    return notice


# ------------------------------------------------------------------------------------------------------------ đơn điện thoại gửi
# Đơn app Bá Nin Quét gửi lên máy chủ trung tâm (17/11/2026): bản ghi đơn mang `form` = LandFormRecord của app (LandFormJson.record —
# ba-nin-quet/.../core/form/LandFormSupport.kt): {form: {template, fullName, idNumber, address, phone, email, attachments, parcel {number,
# sheet, address, area, landUse, term, origin}, since, parcels [...], recipient, place, day, month, year}, locality, hamlet, signature,
# sameParcelNumber}. form_dien_thoai đổi sang ô nhập của trang Nhập đơn (trạng thái form `f` của ui/web/src/components/nhap_don/don.ts —
# cái trang giữ ở form.o_nhap khi lưu) để bản web nạp vào form và Lưu thay đổi như đơn làm trên máy tính.
PHONE_TEMPLATES = ('dat_o', 'nn1', 'nnN')
YEAR_ONLY = 'Chỉ năm'                             # kiểu ô "Sử dụng từ thời điểm" của trang (don.ts CHI_NAM): chữ tự do như app
_LAND_CODE_RE = re.compile(r'^[A-Za-z]{2,4}$')


def is_phone_form(form):
    """`form` của bản ghi đơn là bản app điện thoại gửi (chưa sửa trên máy tính — không có ô nhập của trang)?"""
    return isinstance(form, dict) and isinstance(form.get('form'), dict) and not isinstance(form.get('o_nhap'), dict)


def _tidy(value):
    """Như LandForm.tidy của app: NFC, gộp khoảng trắng; không phải chữ → ''."""
    return ' '.join(unicodedata.normalize('NFC', value).split()) if isinstance(value, str) else ''


def _land_codes(value):
    """Ô Mục đích sử dụng của app → danh sách mã của trang: "odt + cln" → ['ODT', 'CLN'] (như LandForm.landCode); chữ không phải mã → một
    mục gõ tay."""
    texts = _tidy(value)
    if not texts:
        return []
    parts = [part.strip() for part in texts.split('+')]
    return [part.upper() for part in parts] if all(_LAND_CODE_RE.match(part) for part in parts) else [texts]


def phone_form_input(record):
    """Bản ghi đơn app điện thoại gửi → {'o_nhap': ô nhập của trang, 'ngay_don': ngày in trên đơn (date) hoặc None, 'chua_chuyen': [câu
    — phần không đưa được vào form]}. Ô app không có (năm sinh, diện tích chung) để trống; Kính gửi / địa danh dòng ký trang tự theo địa
    bàn. Như app: mẫu lạ → đất ở; đơn đất ở luôn "ONT"; mẫu nhiều thửa chỉ lấy thửa có chữ (thời điểm sử dụng không in ở mẫu này)."""
    record = record if isinstance(record, dict) else {}
    form_data = record.get('form') if isinstance(record.get('form'), dict) else {}
    template = form_data.get('template') if form_data.get('template') in PHONE_TEMPLATES else 'dat_o'
    documents = [_tidy(item) for item in form_data['attachments']] if isinstance(form_data.get('attachments'), list) else ['CCCD', '', '']
    form_input = {'mau': template, 'ho_ten': _tidy(form_data.get('fullName')), 'nam_sinh': '', 'cccd': _tidy(form_data.get('idNumber')), 'dia_chi': _tidy(form_data.get('address')),
         'dien_thoai': _tidy(form_data.get('phone')), 'email': _tidy(form_data.get('email')), 'thua': '', 'to': '', 'dien_tich': '', 'dt_chung': '',
         'dia_chi_thua': '', 'loai': {m: [] for m in PHONE_TEMPLATES}, 'thoi_diem': '', 'thoi_diem_ngay': '', 'thoi_diem_kieu': YEAR_ONLY,
         'thoi_han': '', 'nguon_goc': '', 'gt': (documents[:3] + ['', '', ''])[:3], 'bang': [],
         'tb': {'so': '', 'ngay': '', 'xac_nhan': '', 'noi_nhan': ''}}

    def parcel_row(parcel_data):
        parcel_data = parcel_data if isinstance(parcel_data, dict) else {}
        return {'thua': _tidy(parcel_data.get('number')), 'to': _tidy(parcel_data.get('sheet')), 'dia_chi': _tidy(parcel_data.get('address')), 'dien_tich': _tidy(parcel_data.get('area')),
                'loai_dat': '+'.join(_land_codes(parcel_data.get('landUse'))), 'thoi_han': _tidy(parcel_data.get('term')), 'nguon_goc': _tidy(parcel_data.get('origin'))}
    if template == 'nnN':
        form_input['bang'] = [parcel for parcel in map(parcel_row, form_data['parcels'] if isinstance(form_data.get('parcels'), list) else []) if any(parcel.values())]
    else:
        parcel_data = form_data.get('parcel') if isinstance(form_data.get('parcel'), dict) else {}
        parcel = parcel_row(parcel_data)
        form_input.update(thua=parcel['thua'], to=parcel['to'], dia_chi_thua=parcel['dia_chi'], dien_tich=parcel['dien_tich'], thoi_diem=_tidy(form_data.get('since')),
                 thoi_han=parcel['thoi_han'], nguon_goc=parcel['nguon_goc'])
        form_input['loai'][template] = ['ONT'] if template == 'dat_o' else _land_codes(parcel_data.get('landUse'))
    unconverted = []
    extra_documents = [item for item in documents[3:] if item]
    if extra_documents:
        unconverted.append('Giấy tờ nộp kèm: trang chỉ có ba dòng — chưa đưa vào form: ' + '; '.join(f'"{item}"' for item in extra_documents) + '.')
    suffix = record.get('sameParcelNumber')
    if isinstance(suffix, int) and suffix >= 2:
        unconverted.append(f'Mã có hậu tố "({suffix})" (đơn thứ {suffix} cùng thửa đầu) — trang chưa giữ được hậu tố này nên Lưu thay đổi sẽ bị từ chối vì '
                    'trùng mã đơn đầu; sửa đơn này trên điện thoại.')
    try:
        form_date = date(int(form_data.get('year')), int(form_data.get('month')), int(form_data.get('day')))
    except (TypeError, ValueError):
        form_date = None
    return {'o_nhap': form_input, 'ngay_don': form_date, 'chua_chuyen': unconverted}
