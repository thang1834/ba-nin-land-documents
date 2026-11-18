"""Ô form của trang Nhập đơn đăng ký → dữ liệu cho don_dang_ky.tao_don / tao_thong_bao — một chỗ cho cả hai máy chủ (16/11/2026):
máy chủ giao diện 8501 (ui/api/routers/nhap_don.py) và máy chủ trung tâm cho bản web (trung_tam/routers/nhap_don.py). Lỗi ô nhập →
LoiForm(truong, câu) — mỗi máy chủ đổi thành lỗi 422 `du_lieu_sai` của mình."""

import re
import unicodedata
from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

from core import don_dang_ky as DD

DIEU_KHIEN = re.compile('[\x00-\x08\x0b-\x1f\x7f\ud800-\udfff\ufffe\uffff]')     # cả surrogate lẻ, U+FFFE / U+FFFF (dán từ nơi khác)
Chu = Annotated[str, StringConstraints(max_length=500)]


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


class ThongBao(BaseModel):
    """Ô riêng của Thông báo kết quả đăng ký đất đai (16/11/2026) — DD.tao_thong_bao."""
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
    giay: Literal['don', 'tb'] = 'don'          # xem trước / Word / PDF: đơn hay Thông báo kết quả đăng ký (16/11/2026); Lưu luôn là đơn
    tb: ThongBao = Field(default_factory=ThongBao)


def sach(v):
    """Ký tự XML không nhận (điều khiển, surrogate lẻ, U+FFFE / U+FFFF — dán từ nơi khác) → dấu cách: lõi / lxml sẽ báo nhầm "mẫu
    hỏng" (B22)."""
    return DIEU_KHIEN.sub(' ', v)


def chuan_bi(than: DonForm):
    """Thân yêu cầu → (mã mẫu, dict du_lieu đúng khóa tao_don nhận). Mẫu ngoài danh sách / ngày sai / chữ có {{ }} → LoiForm."""
    if than.mau not in DD.MAU:
        raise LoiForm('mau', 'Mẫu đơn không có trong danh sách — tải lại trang (F5) rồi chọn lại.')
    d = than.du_lieu.model_dump()
    for k, v in list(d.items()):
        if isinstance(v, str):
            d[k] = sach(v)
    d['giay_to'] = [sach(x) for x in d['giay_to']]
    d['cac_thua'] = [{k: sach(v) for k, v in t.items()} for t in d['cac_thua']]
    chu = [v for v in d.values() if isinstance(v, str)] + d['giay_to'] + [v for t in d['cac_thua'] for v in t.values()]
    if any('{{' in v or '}}' in v for v in chu):
        raise LoiForm('du_lieu', 'Chữ gõ không được có "{{" hoặc "}}" (trùng ô giữ chỗ của mẫu Word) — sửa lại ô đó.')
    ngay_dung = d.pop('thoi_diem_ngay')
    if ngay_dung:
        try:
            nd = date.fromisoformat(ngay_dung)
        except ValueError:
            raise LoiForm('thoi_diem_ngay', 'Ngày sử dụng từ thời điểm không hợp lệ — chọn lại ngày.') from None
        if not date(1900, 1, 1) <= nd <= date.today():
            raise LoiForm('thoi_diem_ngay', 'Ngày sử dụng từ thời điểm phải từ 01/01/1900 tới hôm nay.')
        d['thoi_diem'] = nd                     # don_dang_ky._thoi_diem: date → dd/mm/yyyy
    if than.mau == 'nnN':
        for k in ('thua', 'to', 'dia_chi_thua', 'dien_tich', 'dt_chung', 'loai_dat', 'thoi_diem', 'thoi_han', 'nguon_goc'):
            d.pop(k)
    else:
        d.pop('cac_thua')
    return than.mau, d


def canh_bao_anh(anh):
    """Câu nhắc của hộp Lưu theo ảnh đã có ({loại: có?} — chu_ky, truoc, sau): đơn chưa ký, chưa có / mới một mặt thẻ CCCD."""
    cb = []
    if not anh.get('chu_ky'):
        cb.append(CANH_BAO_CHU_KY)
    if not (anh.get('truoc') or anh.get('sau')):
        cb.append(CANH_BAO_THE)
    elif not (anh.get('truoc') and anh.get('sau')):
        cb.append(CANH_BAO_MOT_MAT)
    return cb


def gan_anh(d, anh):
    """Chữ ký + hai mặt thẻ (nếu có) vào du_lieu của tao_don: chèn chữ ký, thêm trang CCCD. anh: {loại: bytes} của phiên đơn."""
    if anh:
        d.update(chu_ky=anh.get('chu_ky'), anh_cccd=(anh.get('truoc'), anh.get('sau')))
    return d


def trang_dau_pdf(pdf):
    """Trang đầu của PDF quét thẻ CCCD → bytes PNG (ocr/extract.render_pdf, pypdfium2) để KhoDon.luu_anh xử lý như ảnh chụp — thẻ chọn
    từ file PDF ở hộp Lưu (8501 và máy chủ trung tâm). PDF hỏng / không có trang → ném lỗi (nơi gọi đổi thành câu 415)."""
    import tempfile
    from pathlib import Path

    from ocr import extract
    with tempfile.TemporaryDirectory(prefix='gtdd_cccd_') as tm:
        p = Path(tm) / 'the.pdf'
        p.write_bytes(pdf)
        trang = extract.render_pdf(p, Path(tm) / 'anh')
        if not trang:
            raise ValueError('PDF không có trang nào')
        return Path(trang[0][1]).read_bytes()


def trang_thai_phien(gon, dang_mo):
    """Trạng thái phiên đơn gửi trang (may_chu/don.gon + đang là đơn đang mở? + đủ để lưu? + có ảnh mặt trước mà chưa đọc được họ tên /
    số CCCD — trang nhắc gõ tay / chụp lại)."""
    anh, c = gon['anh'], gon['cccd']
    return {**gon, 'dang_mo': dang_mo, 'du': all(k in anh for k in ('chu_ky', 'truoc', 'sau')),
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


def ket_qua_thua(gd1, co_buoc1, ds):
    """Tờ / thửa đang gõ (ds: [ToThua]) tra trong danh sách phân loại Bước 1 đã gộp `gd1` ({Mã tờ-thửa chuẩn hóa: dòng}) → [{'to',
    'thua' (như gửi), 'co' (True / False / None — thiếu tờ hay thửa, hoặc không có Bước 1), 'tdp', 'sheet', 'chu' (Tên chủ, không có thì
    Thông tin chủ), 'dien_tich' (như gõ trên đơn), 'loai_dat' (mã Bước 1)}] — 8501 (POST /api/nhap-don/thua) và máy chủ trung tâm."""
    from core import ban_do as BD
    out = []
    for t in ds:
        ma = BD.ma_to_thua(sach(t.to), sach(t.thua)) if co_buoc1 else ''
        rec = gd1.get(ma) if ma else None
        r = rec or {}
        out.append({'to': t.to, 'thua': t.thua, 'co': (rec is not None) if ma else None, 'tdp': r.get('TDP', ''),
                    'sheet': r.get('Sheet nguồn', ''), 'chu': r.get('Tên chủ') or r.get('Thông tin chủ', ''),
                    'dien_tich': dien_tich_don(r.get('Diện tích', '')), 'loai_dat': r.get('Mã loại đất', '')})
    return out


def thong_bao(than: DonForm):
    """Ô Thông báo trong thân → dict của DD.tao_thong_bao (ngày ISO → date; chữ qua sach). Ngày sai → LoiForm."""
    t = {k: sach(v) for k, v in than.tb.model_dump().items()}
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
_MA_LOAI = re.compile(r'^[A-Za-z]{2,4}$')


def la_don_dien_thoai(form):
    """`form` của bản ghi đơn là bản app điện thoại gửi (chưa sửa trên máy tính — không có ô nhập của trang)?"""
    return isinstance(form, dict) and isinstance(form.get('form'), dict) and not isinstance(form.get('o_nhap'), dict)


def _gon(v):
    """Như LandForm.tidy của app: NFC, gộp khoảng trắng; không phải chữ → ''."""
    return ' '.join(unicodedata.normalize('NFC', v).split()) if isinstance(v, str) else ''


def _loai(v):
    """Ô Mục đích sử dụng của app → danh sách mã của trang: "odt + cln" → ['ODT', 'CLN'] (như LandForm.landCode); chữ không phải mã → một
    mục gõ tay."""
    chu = _gon(v)
    if not chu:
        return []
    phan = [p.strip() for p in chu.split('+')]
    return [p.upper() for p in phan] if all(_MA_LOAI.match(p) for p in phan) else [chu]


def form_dien_thoai(ban_ghi):
    """Bản ghi đơn app điện thoại gửi → {'o_nhap': ô nhập của trang, 'ngay_don': ngày in trên đơn (date) hoặc None, 'chua_chuyen': [câu
    — phần không đưa được vào form]}. Ô app không có (năm sinh, diện tích chung) để trống; Kính gửi / địa danh dòng ký trang tự theo địa
    bàn. Như app: mẫu lạ → đất ở; đơn đất ở luôn "ONT"; mẫu nhiều thửa chỉ lấy thửa có chữ (thời điểm sử dụng không in ở mẫu này)."""
    ban_ghi = ban_ghi if isinstance(ban_ghi, dict) else {}
    f = ban_ghi.get('form') if isinstance(ban_ghi.get('form'), dict) else {}
    mau = f.get('template') if f.get('template') in MAU_DIEN_THOAI else 'dat_o'
    giay = [_gon(x) for x in f['attachments']] if isinstance(f.get('attachments'), list) else ['CCCD', '', '']
    o = {'mau': mau, 'ho_ten': _gon(f.get('fullName')), 'nam_sinh': '', 'cccd': _gon(f.get('idNumber')), 'dia_chi': _gon(f.get('address')),
         'dien_thoai': _gon(f.get('phone')), 'email': _gon(f.get('email')), 'thua': '', 'to': '', 'dien_tich': '', 'dt_chung': '',
         'dia_chi_thua': '', 'loai': {m: [] for m in MAU_DIEN_THOAI}, 'thoi_diem': '', 'thoi_diem_ngay': '', 'thoi_diem_kieu': CHI_NAM,
         'thoi_han': '', 'nguon_goc': '', 'gt': (giay[:3] + ['', '', ''])[:3], 'bang': [],
         'tb': {'so': '', 'ngay': '', 'xac_nhan': '', 'noi_nhan': ''}}

    def thua(p):
        p = p if isinstance(p, dict) else {}
        return {'thua': _gon(p.get('number')), 'to': _gon(p.get('sheet')), 'dia_chi': _gon(p.get('address')), 'dien_tich': _gon(p.get('area')),
                'loai_dat': '+'.join(_loai(p.get('landUse'))), 'thoi_han': _gon(p.get('term')), 'nguon_goc': _gon(p.get('origin'))}
    if mau == 'nnN':
        o['bang'] = [t for t in map(thua, f['parcels'] if isinstance(f.get('parcels'), list) else []) if any(t.values())]
    else:
        p = f.get('parcel') if isinstance(f.get('parcel'), dict) else {}
        t = thua(p)
        o.update(thua=t['thua'], to=t['to'], dia_chi_thua=t['dia_chi'], dien_tich=t['dien_tich'], thoi_diem=_gon(f.get('since')),
                 thoi_han=t['thoi_han'], nguon_goc=t['nguon_goc'])
        o['loai'][mau] = ['ONT'] if mau == 'dat_o' else _loai(p.get('landUse'))
    chua = []
    thua_dong = [x for x in giay[3:] if x]
    if thua_dong:
        chua.append('Giấy tờ nộp kèm: trang chỉ có ba dòng — chưa đưa vào form: ' + '; '.join(f'"{x}"' for x in thua_dong) + '.')
    n = ban_ghi.get('sameParcelNumber')
    if isinstance(n, int) and n >= 2:
        chua.append(f'Mã có hậu tố "({n})" (đơn thứ {n} cùng thửa đầu) — trang chưa giữ được hậu tố này nên Lưu thay đổi sẽ bị từ chối vì '
                    'trùng mã đơn đầu; sửa đơn này trên điện thoại.')
    try:
        ngay = date(int(f.get('year')), int(f.get('month')), int(f.get('day')))
    except (TypeError, ValueError):
        ngay = None
    return {'o_nhap': o, 'ngay_don': ngay, 'chua_chuyen': chua}


# ------------------------------------------------------------------------------------------------------------ hồ sơ OCR đơn
# Hồ sơ đơn ĐKĐĐ trong phiên OCR đơn của thôn (ddk_<thôn> — quét giấy, Bước 4 đọc) ở cột Theo ngày (18/11/2026, người dùng: "Đối với các
# đơn được scan và ocr đã xử lý thì cũng load data ra nhé"): bấm → nạp kết quả đọc vào form như một đơn mới. form_ocr đổi <Mã>.json của
# Bước 4 (phần `don` — scripts/ocr/don_dkdd.py; thiếu thì dòng người–thửa `rows`) sang ô nhập của trang, như form_dien_thoai.
def _sach_ocr(s):
    """Chữ đọc từ đơn quét → chữ cho ô: bỏ dấu chấm / hai chấm của dòng kẻ dính hai đầu ("....Nguyễn Văn A", "........."), chữ đánh dấu
    không đọc được ("[không đọc được]") và chữ không có số / chữ cái nào → ''."""
    s = _gon(s)
    if s.startswith('[') and s.endswith(']'):
        return ''
    s = s.strip('.…:;,-_ ')
    return s if any(c.isalnum() for c in s) else ''


def _gt(o):
    """Giá trị một ô kết quả đọc ({raw, value, …} hoặc giá trị trần) → chữ gọn."""
    v = o.get('value') if isinstance(o, dict) else o
    if isinstance(v, float):
        return dien_tich_don(v)
    return _sach_ocr(str(v)) if v not in (None, '') else ''


def _ten(o):
    """Họ tên: chữ đọc nguyên (raw — giữ chữ thường / hoa như trên đơn) nếu cùng người với value đã chuẩn hóa, không thì value."""
    raw = _sach_ocr(o.get('raw') or '') if isinstance(o, dict) else ''
    gt = _gt(o)
    return raw if raw and raw.casefold() == gt.casefold() else gt


def form_ocr(kq):
    """Kết quả đọc một hồ sơ đơn (<Mã>.json Bước 4) → {'o_nhap': ô nhập của trang, 'ngay_don': ngày ký trên đơn (date) hoặc None}.
    Mẫu: từ hai thửa → nhiều thửa; một thửa có mã ONT / ODT → đất ở, còn lại nông nghiệp một thửa. Ô không đọc được để trống."""
    kq = kq if isinstance(kq, dict) else {}
    d = kq.get('don') if isinstance(kq.get('don'), dict) else {}
    rows = [r for r in kq.get('rows') or [] if isinstance(r, dict)]
    r0 = rows[0] if rows else {}
    cac = []
    for t in d.get('thua') if isinstance(d.get('thua'), list) else []:
        t = t if isinstance(t, dict) else {}
        cac.append({'thua': _gt(t.get('so_thua')), 'to': _gt(t.get('so_to')), 'dia_chi': _gt(t.get('dia_chi')),
                    'dien_tich': dien_tich_don(_gt(t.get('dien_tich'))), 'loai_dat': '+'.join(_loai(_gt(t.get('loai_dat')))),
                    'thoi_han': _gt(t.get('thoi_han')), 'nguon_goc': _gt(t.get('nguon_goc'))})
    cac = [t for t in cac if any(t.values())]
    if not cac:
        cac = [{'thua': _gt(r.get('U')), 'to': _gt(r.get('T')), 'dia_chi': _gt(r.get('X')), 'dien_tich': dien_tich_don(_gt(r.get('AA'))),
                'loai_dat': '+'.join(_loai(_gt(r.get('Z')))), 'thoi_han': '', 'nguon_goc': ''} for r in rows]
        cac = [t for t in cac if t['thua'] or t['to']]
    ma_loai = {m for t in cac for m in t['loai_dat'].split('+') if m}
    mau = 'nnN' if len(cac) >= 2 else 'dat_o' if ma_loai & {'ONT', 'ODT'} else 'nn1'
    nam = _gt(r0.get('J'))[:4]
    o = {'mau': mau, 'ho_ten': _ten(d.get('ho_ten')) or _gt(r0.get('H')), 'nam_sinh': nam if nam.isdigit() else '',
         'cccd': _gt(d.get('so_cccd')) or _gt(r0.get('I')), 'dia_chi': _gt(d.get('dia_chi_chu')), 'dien_thoai': _gt(d.get('dien_thoai')),
         'email': '', 'thua': '', 'to': '', 'dien_tich': '', 'dt_chung': '', 'dia_chi_thua': '', 'loai': {m: [] for m in MAU_DIEN_THOAI},
         'thoi_diem': _gt(d.get('thoi_diem')), 'thoi_diem_ngay': '', 'thoi_diem_kieu': CHI_NAM, 'thoi_han': '', 'nguon_goc': '',
         'gt': ['CCCD', '', ''], 'bang': [], 'tb': {'so': '', 'ngay': '', 'xac_nhan': '', 'noi_nhan': ''}}
    if mau == 'nnN':
        o['bang'] = cac
    elif cac:
        t = cac[0]
        o.update(thua=t['thua'], to=t['to'], dia_chi_thua=t['dia_chi'], dien_tich=t['dien_tich'], thoi_han=t['thoi_han'], nguon_goc=t['nguon_goc'])
        o['loai'][mau] = [m for m in t['loai_dat'].split('+') if m]
    try:
        ngay = datetime.strptime(_gt(d.get('ngay_ky')), '%d/%m/%Y').date()
    except ValueError:
        ngay = None
    return {'o_nhap': o, 'ngay_don': ngay}
