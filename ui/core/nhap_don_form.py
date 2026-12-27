"""Ô form của trang Nhập đơn đăng ký → dữ liệu cho don_dang_ky.create_form / create_notice — một chỗ cho cả hai máy chủ (16/11/2026):
máy chủ giao diện 8501 (ui/api/routers/nhap_don.py) và máy chủ trung tâm cho bản web (trung_tam/routers/nhap_don.py). Lỗi ô nhập →
LoiForm(truong, câu) — mỗi máy chủ đổi thành lỗi 422 `du_lieu_sai` của mình."""

import re
import unicodedata
from datetime import date
from typing import Annotated, Literal

from pydantic import AliasChoices, BaseModel, Field, StringConstraints

from core import don_dang_ky as DD

CONTROL_RE = re.compile('[\x00-\x08\x0b-\x1f\x7f\ud800-\udfff\ufffe\uffff]')     # cả surrogate lẻ, U+FFFE / U+FFFF (dán từ nơi khác)
Chu = Annotated[str, StringConstraints(max_length=500)]
SO_THANH_VIEN_TOI_DA = 50                       # dòng Mẫu số 15a tối đa — trang: don.ts SO_THANH_VIEN_TOI_DA (cùng số)


CANH_BAO_CHU_KY = 'Chưa có chữ ký từ điện thoại — "<Mã> - GCN.pdf" là đơn chưa ký (in ra ký tay, hoặc ký trên điện thoại rồi lưu).'
CANH_BAO_THE = ('Chưa có ảnh CCCD — hồ sơ lưu không có "<Mã> - GT.pdf", dòng báo cáo thiếu ngày sinh / giới tính (Bước 5 xếp Chưa đạt chuẩn): '
                'chụp bằng điện thoại hoặc chọn file ảnh / PDF thẻ ở trên, hoặc lưu rồi bổ sung sau.')
CANH_BAO_MOT_MAT = 'Mới có một mặt thẻ CCCD — nên nạp đủ hai mặt.'


class LoiForm(ValueError):
    """Ô nhập sai: truong (tên ô, như đường dẫn trong thân JSON) + câu cho người dùng."""

    def __init__(self, truong, cau):
        super().__init__(cau)
        self.truong = truong


class Thua(BaseModel):
    thua: Chu = ''
    to: Chu = ''
    dia_chi: Chu = ''
    dien_tich: Chu = ''
    loai_dat: Chu = ''
    thoi_han: Chu = ''
    nguon_goc: Chu = ''


class ThanhVien(BaseModel):
    """Một dòng bảng Mẫu số 15a — người sử dụng chung thửa đất (27/11/2026): cột (2)–(8) của mẫu (DD.CO_OWNER_FIELDS)."""
    ho_ten: Chu = ''
    nam_sinh: Chu = ''
    loai_giay_to: Chu = ''
    so_giay_to: Chu = ''
    ngay_cap: Chu = ''
    noi_cap: Chu = ''
    dia_chi: Chu = ''


class DuLieu(BaseModel):
    ho_ten: Chu = ''
    nam_sinh: Chu = ''                          # PL01 (2): in sau họ tên (16/11/2026)
    cccd: Chu = ''
    dia_chi: Chu = ''
    dien_thoai: Chu = ''
    email: Chu = ''
    giay_to: list[Chu] = Field(default_factory=lambda: ['CCCD', '', ''], max_length=3)
    thua: Chu = ''
    to: Chu = ''
    dia_chi_thua: Chu = ''
    dien_tich: Chu = ''
    dt_chung: Chu = ''                          # diện tích sử dụng chung — riêng = tổng − chung (PL01, 16/11/2026)
    loai_dat: Chu = ''
    thoi_diem: Chu = ''                         # kiểu Chỉ năm: chữ tự do ("1993", "trước 1980")
    thoi_diem_ngay: str = ''                    # kiểu Ngày tháng năm: ISO yyyy-mm-dd → đơn in dd/mm/yyyy (PR #138)
    thoi_han: Chu = ''
    nguon_goc: Chu = ''
    cac_thua: list[Thua] = Field(default_factory=list, max_length=300)
    chung_quyen: list[ThanhVien] | None = Field(None, max_length=SO_THANH_VIEN_TOI_DA)   # None: không chung quyền; danh sách → đơn kèm trang Mẫu số 15a


class ThongBao(BaseModel):
    """Ô riêng của Thông báo kết quả đăng ký đất đai (16/11/2026) — DD.create_notice."""
    so: Chu = ''
    ngay: str = Field('', max_length=10)        # ISO yyyy-mm-dd; '' = hôm nay
    ngay_dk: str = Field('', max_length=10)     # ngày đăng ký (dd/mm/yyyy — ngày đơn đã lưu) trong nội dung xác nhận mặc định
    xac_nhan: str = Field('', max_length=3000)
    noi_nhan: str = Field('', max_length=1000)


class ToThua(BaseModel):
    to: Chu = ''
    thua: Chu = ''


class TraThua(BaseModel):
    thua: list[ToThua] = Field(default_factory=list, max_length=300)


class DonForm(BaseModel):
    mau: str
    du_lieu: DuLieu
    documents: Literal['don', 'tb'] = Field('don', validation_alias=AliasChoices('giay', 'documents'))  # khóa JSON giữ 'giay' (giao diện/Rust); xem trước / Word / PDF: đơn hay Thông báo; Lưu luôn là đơn
    tb: ThongBao = Field(default_factory=ThongBao)


def sach(v):
    """Ký tự XML không nhận (điều khiển, surrogate lẻ, U+FFFE / U+FFFF — dán từ nơi khác) → dấu cách: lõi / lxml sẽ báo nhầm "mẫu
    hỏng" (B22)."""
    return CONTROL_RE.sub(' ', v)


def chuan_bi(body: DonForm):
    """Thân yêu cầu → (mã mẫu, dict du_lieu đúng khóa create_form nhận). Mẫu ngoài danh sách / ngày sai / chữ có {{ }} → LoiForm."""
    if body.mau not in DD.FORM_TYPES:
        raise LoiForm('mau', 'Mẫu đơn không có trong danh sách — tải lại trang (F5) rồi chọn lại.')
    d = body.du_lieu.model_dump()
    for k, v in list(d.items()):
        if isinstance(v, str):
            d[k] = sach(v)
    d['giay_to'] = [sach(x) for x in d['giay_to']]
    d['cac_thua'] = [{k: sach(v) for k, v in t.items()} for t in d['cac_thua']]
    if d['chung_quyen'] is not None:
        d['chung_quyen'] = [{k: sach(v) for k, v in t.items()} for t in d['chung_quyen']]
    texts = [v for v in d.values() if isinstance(v, str)] + d['giay_to'] + [v for t in d['cac_thua'] for v in t.values()]
    texts += [v for t in d['chung_quyen'] or () for v in t.values()]
    if any('{{' in v or '}}' in v for v in texts):
        raise LoiForm('du_lieu', 'Chữ gõ không được có "{{" hoặc "}}" (trùng ô giữ chỗ của mẫu Word) — sửa lại ô đó.')
    exact_date = d.pop('thoi_diem_ngay')
    if exact_date:
        try:
            parsed_date = date.fromisoformat(exact_date)
        except ValueError:
            raise LoiForm('thoi_diem_ngay', 'Ngày sử dụng từ thời điểm không hợp lệ — chọn lại ngày.') from None
        if not date(1900, 1, 1) <= parsed_date <= DD.today():
            raise LoiForm('thoi_diem_ngay', 'Ngày sử dụng từ thời điểm phải từ 01/01/1900 tới hôm nay.')
        d['thoi_diem'] = parsed_date                     # don_dang_ky._start_date_text: date → dd/mm/yyyy
    if body.mau == 'nnN':
        for k in ('thua', 'to', 'dia_chi_thua', 'dien_tich', 'dt_chung', 'loai_dat', 'thoi_diem', 'thoi_han', 'nguon_goc'):
            d.pop(k)
    else:
        d.pop('cac_thua')
    return body.mau, d


def canh_bao_anh(anh):
    """Câu nhắc của hộp Lưu theo ảnh đã có ({loại: có?} — chu_ky, truoc, sau): đơn chưa ký, chưa có / mới một mặt thẻ CCCD."""
    warnings = []
    if not anh.get('chu_ky'):
        warnings.append(CANH_BAO_CHU_KY)
    if not (anh.get('truoc') or anh.get('sau')):
        warnings.append(CANH_BAO_THE)
    elif not (anh.get('truoc') and anh.get('sau')):
        warnings.append(CANH_BAO_MOT_MAT)
    return warnings


def gan_anh(d, anh):
    """Chữ ký + hai mặt thẻ (nếu có) vào du_lieu của create_form: chèn chữ ký, thêm trang CCCD. anh: {loại: bytes} của phiên đơn."""
    if anh:
        d.update(chu_ky=anh.get('chu_ky'), anh_cccd=(anh.get('truoc'), anh.get('sau')))
    return d


# thẻ CCCD từ PDF: dời sang core/the_pdf (28/11/2026 — mô-đun nhẹ cho tiến trình con giải mã của máy chủ trung tâm), giữ tên cũ ở đây
from core.the_pdf import TI_LE_THE, the_tu_gt_pdf, trang_dau_pdf  # noqa: E402, F401


def trang_thai_phien(summary, is_open):
    """Trạng thái phiên đơn gửi trang (may_chu/don.gon + đang là đơn đang mở? + đủ để lưu? + có ảnh mặt trước mà chưa đọc được họ tên /
    số CCCD — trang nhắc gõ tay / chụp lại)."""
    anh, c = summary['anh'], summary['cccd']
    return {**summary, 'dang_mo': is_open, 'du': all(k in anh for k in ('chu_ky', 'truoc', 'sau')),
            'co_cccd': 'truoc' in anh or 'sau' in anh, 'chua_doc': 'truoc' in anh and not (c['so'] or c['ho_ten'])}


def dien_tich_don(v):
    """Diện tích Bước 1 ("1436.3", "300.0", "1.436,3") → chữ gõ trên đơn: dấu phẩy thập phân, bỏ ".0" ("1436,3", "300"); không phải số →
    giữ nguyên."""
    s = str(v or '').strip()
    try:
        x = float(s.replace('.', '').replace(',', '.') if s.count('.') > 1 or (',' in s and '.' in s and s.find('.') < s.find(','))
                  else s.replace(',', '.'))
    except ValueError:
        return s
    return (f'{x:.4f}'.rstrip('0').rstrip('.') or '0').replace('.', ',')


def ket_qua_thua(step1, has_step1, items):
    """Tờ / thửa đang gõ (ds: [ToThua]) tra trong danh sách phân loại Bước 1 đã gộp `gd1` ({Mã tờ-thửa chuẩn hóa: dòng}) → [{'to',
    'thua' (như gửi), 'co' (True / False / None — thiếu tờ hay thửa, hoặc không có Bước 1), 'tdp', 'sheet', 'chu' (Tên chủ, không có thì
    Thông tin chủ), 'dien_tich' (như gõ trên đơn), 'loai_dat' (mã Bước 1)}] — 8501 (POST /api/nhap-don/thua) và máy chủ trung tâm."""
    from core import ban_do as BD
    out = []
    for t in items:
        code = BD.parcel_key(sach(t.to), sach(t.thua)) if has_step1 else ''
        record = step1.get(code) if code else None
        r = record or {}
        out.append({'to': t.to, 'thua': t.thua, 'co': (record is not None) if code else None, 'tdp': r.get('TDP', ''),
                    'sheet': r.get('Sheet nguồn', ''), 'chu': r.get('Tên chủ') or r.get('Thông tin chủ', ''),
                    'dien_tich': dien_tich_don(r.get('Diện tích', '')), 'loai_dat': r.get('Mã loại đất', '')})
    return out


def thong_bao(body: DonForm):
    """Ô Thông báo trong thân → dict của DD.create_notice (ngày ISO → date; chữ qua sach). Ngày sai → LoiForm."""
    t = {k: sach(v) for k, v in body.tb.model_dump().items()}
    try:
        t['ngay'] = date.fromisoformat(t['ngay']) if t['ngay'] else None
    except ValueError:
        raise LoiForm('tb.ngay', 'Ngày thông báo không hợp lệ — chọn lại ngày.') from None
    return t


# ------------------------------------------------------------------------------------------------------------ đơn điện thoại gửi
# Đơn app Bá Nin Quét gửi lên máy chủ trung tâm (17/11/2026): bản ghi đơn mang `form` = LandFormRecord của app (LandFormJson.record —
# ba-nin-quet/.../core/form/LandFormSupport.kt): {form: {template, fullName, idNumber, address, phone, email, attachments, parcel {number,
# sheet, address, area, landUse, term, origin}, since, parcels [...], recipient, place, day, month, year}, locality, hamlet, signature,
# sameParcelNumber}. form_dien_thoai đổi sang ô nhập của trang Nhập đơn (trạng thái form `f` của ui/web/src/components/nhap_don/don.ts —
# cái trang giữ ở form.o_nhap khi lưu) để bản web nạp vào form và Lưu thay đổi như đơn làm trên máy tính.
MAU_DIEN_THOAI = ('dat_o', 'nn1', 'nnN')
CHI_NAM = 'Chỉ năm'                             # kiểu ô "Sử dụng từ thời điểm" của trang (don.ts CHI_NAM): chữ tự do như app
_LAND_CODE_RE = re.compile(r'^[A-Za-z]{2,4}$')


def la_don_dien_thoai(form):
    """`form` của bản ghi đơn là bản app điện thoại gửi (chưa sửa trên máy tính — không có ô nhập của trang)?"""
    return isinstance(form, dict) and isinstance(form.get('form'), dict) and not isinstance(form.get('o_nhap'), dict)


def _tidy(v):
    """Như LandForm.tidy của app: NFC, gộp khoảng trắng; không phải chữ → ''."""
    return ' '.join(unicodedata.normalize('NFC', v).split()) if isinstance(v, str) else ''


def _loai(v):
    """Ô Mục đích sử dụng của app → danh sách mã của trang: "odt + cln" → ['ODT', 'CLN'] (như LandForm.landCode); chữ không phải mã → một
    mục gõ tay."""
    texts = _tidy(v)
    if not texts:
        return []
    parts = [p.strip() for p in texts.split('+')]
    return [p.upper() for p in parts] if all(_LAND_CODE_RE.match(p) for p in parts) else [texts]


def form_dien_thoai(record):
    """Bản ghi đơn app điện thoại gửi → {'o_nhap': ô nhập của trang, 'ngay_don': ngày in trên đơn (date) hoặc None, 'chua_chuyen': [câu
    — phần không đưa được vào form]}. Ô app không có (năm sinh, diện tích chung) để trống; Kính gửi / địa danh dòng ký trang tự theo địa
    bàn. Như app: mẫu lạ → đất ở; đơn đất ở luôn "ONT"; mẫu nhiều thửa chỉ lấy thửa có chữ (thời điểm sử dụng không in ở mẫu này)."""
    record = record if isinstance(record, dict) else {}
    f = record.get('form') if isinstance(record.get('form'), dict) else {}
    mau = f.get('template') if f.get('template') in MAU_DIEN_THOAI else 'dat_o'
    documents = [_tidy(x) for x in f['attachments']] if isinstance(f.get('attachments'), list) else ['CCCD', '', '']
    o = {'mau': mau, 'ho_ten': _tidy(f.get('fullName')), 'nam_sinh': '', 'cccd': _tidy(f.get('idNumber')), 'dia_chi': _tidy(f.get('address')),
         'dien_thoai': _tidy(f.get('phone')), 'email': _tidy(f.get('email')), 'thua': '', 'to': '', 'dien_tich': '', 'dt_chung': '',
         'dia_chi_thua': '', 'loai': {m: [] for m in MAU_DIEN_THOAI}, 'thoi_diem': '', 'thoi_diem_ngay': '', 'thoi_diem_kieu': CHI_NAM,
         'thoi_han': '', 'nguon_goc': '', 'gt': (documents[:3] + ['', '', ''])[:3], 'bang': [],
         'tb': {'so': '', 'ngay': '', 'xac_nhan': '', 'noi_nhan': ''}}

    def thua(p):
        p = p if isinstance(p, dict) else {}
        return {'thua': _tidy(p.get('number')), 'to': _tidy(p.get('sheet')), 'dia_chi': _tidy(p.get('address')), 'dien_tich': _tidy(p.get('area')),
                'loai_dat': '+'.join(_loai(p.get('landUse'))), 'thoi_han': _tidy(p.get('term')), 'nguon_goc': _tidy(p.get('origin'))}
    if mau == 'nnN':
        o['bang'] = [t for t in map(thua, f['parcels'] if isinstance(f.get('parcels'), list) else []) if any(t.values())]
    else:
        p = f.get('parcel') if isinstance(f.get('parcel'), dict) else {}
        t = thua(p)
        o.update(thua=t['thua'], to=t['to'], dia_chi_thua=t['dia_chi'], dien_tich=t['dien_tich'], thoi_diem=_tidy(f.get('since')),
                 thoi_han=t['thoi_han'], nguon_goc=t['nguon_goc'])
        o['loai'][mau] = ['ONT'] if mau == 'dat_o' else _loai(p.get('landUse'))
    unconverted = []
    extra_documents = [x for x in documents[3:] if x]
    if extra_documents:
        unconverted.append('Giấy tờ nộp kèm: trang chỉ có ba dòng — chưa đưa vào form: ' + '; '.join(f'"{x}"' for x in extra_documents) + '.')
    n = record.get('sameParcelNumber')
    if isinstance(n, int) and n >= 2:
        unconverted.append(f'Mã có hậu tố "({n})" (đơn thứ {n} cùng thửa đầu) — trang chưa giữ được hậu tố này nên Lưu thay đổi sẽ bị từ chối vì '
                    'trùng mã đơn đầu; sửa đơn này trên điện thoại.')
    try:
        ngay = date(int(f.get('year')), int(f.get('month')), int(f.get('day')))
    except (TypeError, ValueError):
        ngay = None
    return {'o_nhap': o, 'ngay_don': ngay, 'chua_chuyen': unconverted}
