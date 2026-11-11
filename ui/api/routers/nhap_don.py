"""Trang Nhập đơn đăng ký (04-tiep-nhan-nhap-don-doi-ten.md phần Nhập đơn + "Bổ sung sau soát"; trang Streamlit ui/views/12_nhap_don.py).
Phần thuần ui/core/don_dang_ky.py dùng lại nguyên (Bước 3 nạp theo tên module qua paths.load_script — chạy được ở bản đóng gói, ND-13).

- Trang KHÔNG ghi gì (ND-01): ba tuyến chỉ đọc mẫu / danh mục / thon.json và trả HTML hay .docx dựng trong bộ nhớ. Dùng được ở chế độ
  kho (thôn đọc thon.json trên máy như thanh bên) và khi đang có việc chạy (ND-14); cổng của vỏ vẫn chặn chế độ kho chưa đăng nhập /
  chưa chia sẻ, chưa chọn địa bàn (C-05, C-06) — nên config.can_dia_ban() không ném SystemExit (A7).
- Mặc định (Kính gửi, Địa danh, loại đất, địa chỉ thôn) theo địa bàn của NGỮ CẢNH: nc_doc so header của tab, tab cũ → 409 ngu_canh_doi
  (SPA đặt lại các ô theo địa bàn mới và báo — Q9, ND-04), không bao giờ xem trước / tải đơn của địa bàn khác mà không báo.
- Xem trước / Word nhận cả form trong thân POST (không lên URL, không ghi nhật ký — C-04, B25); phản hồi /api/* đã no-store.
- Mẫu thiếu / hỏng (kể cả không phải zip — A8) / còn ô {{…}} → 422 mau_loi với câu "Không điền được mẫu đơn: …" (ND-12).
- PR #138: Mục đích sử dụng nhiều mã ghép '+' ("ODT+CLN", trình duyệt ghép, lõi chuẩn hóa), Sử dụng từ thời điểm theo năm (chữ) hoặc
  ngày tháng năm (thoi_diem_ngay ISO → date).
"""

import re
from datetime import date
from typing import Annotated
from urllib.parse import quote

from core import don_dang_ky as DD
from core import ra_soat, thong_bao
from fastapi import APIRouter, Depends
from fastapi.responses import Response
from pydantic import BaseModel, Field, StringConstraints

from api.loi import LoiApi
from api.ngu_canh import NC, nc_doc

router = APIRouter(prefix='/api/nhap-don', tags=['nhap-don'])
KHAC = 'Khác — gõ tay…'
_DIEU_KHIEN = re.compile('[\x00-\x08\x0b-\x1f\x7f\ud800-\udfff\ufffe\uffff]')     # cả surrogate lẻ, U+FFFE / U+FFFF (dán từ nơi khác)
Chu = Annotated[str, StringConstraints(max_length=500)]


class Thua(BaseModel):
    thua: Chu = ''
    to: Chu = ''
    dia_chi: Chu = ''
    dien_tich: Chu = ''
    loai_dat: Chu = ''
    thoi_han: Chu = ''
    nguon_goc: Chu = ''


class DuLieu(BaseModel):
    kinh_gui: Chu = ''
    dia_danh: Chu = ''
    ngay: str = ''                              # ISO yyyy-mm-dd; trống → hôm nay (ngày máy chủ)
    ho_ten: Chu = ''
    cccd: Chu = ''
    dia_chi: Chu = ''
    dien_thoai: Chu = ''
    email: Chu = ''
    giay_to: list[Chu] = Field(default_factory=lambda: ['CCCD', '', ''], max_length=3)
    thua: Chu = ''
    to: Chu = ''
    dia_chi_thua: Chu = ''
    dien_tich: Chu = ''
    loai_dat: Chu = ''
    thoi_diem: Chu = ''                         # kiểu Chỉ năm: chữ tự do ("1993", "trước 1980")
    thoi_diem_ngay: str = ''                    # kiểu Ngày tháng năm: ISO yyyy-mm-dd → đơn in dd/mm/yyyy (PR #138)
    thoi_han: Chu = ''
    nguon_goc: Chu = ''
    cac_thua: list[Thua] = Field(default_factory=list, max_length=300)


class Don(BaseModel):
    mau: str
    du_lieu: DuLieu


def _sai(truong, cau):
    return LoiApi(422, 'du_lieu_sai', cau, truong=truong)


def _sach(v):
    """Ký tự XML không nhận (điều khiển, surrogate lẻ, U+FFFE / U+FFFF — dán từ nơi khác) → dấu cách: lõi / lxml sẽ báo nhầm "mẫu
    hỏng" (B22)."""
    return _DIEU_KHIEN.sub(' ', v)


def chuan_bi(than: Don):
    """Thân yêu cầu → (mã mẫu, dict du_lieu đúng khóa tao_don nhận). Mẫu ngoài danh sách / ngày sai / chữ có {{ }} → 422."""
    if than.mau not in DD.MAU:
        raise _sai('mau', 'Mẫu đơn không có trong danh sách — tải lại trang (F5) rồi chọn lại.')
    d = than.du_lieu.model_dump()
    for k, v in list(d.items()):
        if isinstance(v, str):
            d[k] = _sach(v)
    d['giay_to'] = [_sach(x) for x in d['giay_to']]
    d['cac_thua'] = [{k: _sach(v) for k, v in t.items()} for t in d['cac_thua']]
    chu = [v for v in d.values() if isinstance(v, str)] + d['giay_to'] + [v for t in d['cac_thua'] for v in t.values()]
    if any('{{' in v or '}}' in v for v in chu):
        raise _sai('du_lieu', 'Chữ gõ không được có "{{" hoặc "}}" (trùng ô giữ chỗ của mẫu Word) — sửa lại ô đó.')
    try:
        d['ngay'] = date.fromisoformat(d['ngay']) if d['ngay'] else date.today()
    except ValueError:
        raise _sai('ngay', 'Ngày làm đơn không hợp lệ — chọn lại ngày.') from None
    ngay_dung = d.pop('thoi_diem_ngay')
    if ngay_dung:
        try:
            nd = date.fromisoformat(ngay_dung)
        except ValueError:
            raise _sai('thoi_diem_ngay', 'Ngày sử dụng từ thời điểm không hợp lệ — chọn lại ngày.') from None
        if not date(1900, 1, 1) <= nd <= date.today():
            raise _sai('thoi_diem_ngay', 'Ngày sử dụng từ thời điểm phải từ 01/01/1900 tới hôm nay.')
        d['thoi_diem'] = nd                     # don_dang_ky._thoi_diem: date → dd/mm/yyyy
    if than.mau == 'nnN':
        for k in ('thua', 'to', 'dia_chi_thua', 'dien_tich', 'loai_dat', 'thoi_diem', 'thoi_han', 'nguon_goc'):
            d.pop(k)
    else:
        d.pop('cac_thua')
    return than.mau, d


def dien(mau, d):
    """tao_don → Document; mọi lỗi của mẫu (thiếu mẫu, không phải .docx, còn ô {{…}}, BadZipFile — A8, lỗi python-docx khác) → 422 mau_loi đúng câu của trang."""
    try:
        return DD.tao_don(mau, d)
    except Exception as e:  # noqa: BLE001 — mẫu do người dùng thay: mọi lỗi đọc / điền là "mẫu hỏng", không phải lỗi chương trình
        raise LoiApi(422, 'mau_loi', f'Không điền được mẫu đơn: {thong_bao.cau_loi(e)} — kiểm ba mẫu Word trong data/templates/word/ '
                     '(đúng tên như Bước 3, còn đủ ô {{…}}).') from None


@router.get('/mac-dinh')
def mac_dinh(nc: NC = Depends(nc_doc())):
    """Giá trị điền sẵn và danh sách chọn theo địa bàn của ngữ cảnh (ND-15, ND-18, ND-20)."""
    thon = ra_soat.dia_chi_thon()
    return {'dia_ban': nc.dia_ban, 'mau': [{'ma': m, 'nhan': DD.nhan_mau(m)} for m in DD.MAU],
            'kinh_gui': DD.kinh_gui_mac_dinh(), 'dia_danh': DD.dia_danh_mac_dinh(), 'hom_nay': date.today().isoformat(),
            'dia_chi_thon': thon, 'khac': KHAC,
            'loai_dat': {m: [[ma, ten] for ma, ten in DD.loai_dat(m)] for m in DD.MAU},
            'loai_dat_mac_dinh': {m: DD.loai_dat_mac_dinh(m) or '' for m in DD.MAU},
            'thoi_han': list(DD.THOI_HAN), 'nguon_goc': list(DD.NGUON_GOC), 'giay_to_mac_dinh': ['CCCD', '', '']}


@router.post('/xem-truoc')
def xem_truoc(than: Don, nc: NC = Depends(nc_doc())):
    """Bản xem trước = bản in: HTML của html_don dựng từ chính file Word đã điền (ND-03), mọi chữ đã html.escape (ND-05); tiêu đề tài
    liệu = tên file bỏ .docx (ND-24)."""
    mau, d = chuan_bi(than)
    doc = dien(mau, d)
    ten = DD.ten_file(mau, d)
    return {'html': DD.html_don(doc, ten.removesuffix('.docx')), 'ten_file': ten}


@router.post('/word')
def word(than: Don, nc: NC = Depends(nc_doc())):
    """⬇ Tải Word: .docx tính lúc bấm, tên như Bước 3 (ND-10)."""
    mau, d = chuan_bi(than)
    doc = dien(mau, d)
    ten = DD.ten_file(mau, d)
    ascii_ten = ten.encode('ascii', 'ignore').decode() or 'Don_dang_ky.docx'
    return Response(DD.docx_bytes(doc), media_type=DD.MIME_DOCX,
                    headers={'Content-Disposition': f'attachment; filename="{ascii_ten}"; filename*=utf-8\'\'{quote(ten)}'})

