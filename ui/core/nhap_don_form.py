"""Ô form của trang Nhập đơn đăng ký → dữ liệu cho don_dang_ky.tao_don / tao_thong_bao — một chỗ cho cả hai máy chủ (16/11/2026):
máy chủ giao diện 8501 (ui/api/routers/nhap_don.py) và máy chủ trung tâm cho bản web (trung_tam/routers/nhap_don.py). Lỗi ô nhập →
LoiForm(truong, câu) — mỗi máy chủ đổi thành lỗi 422 `du_lieu_sai` của mình."""

import re
from datetime import date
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
