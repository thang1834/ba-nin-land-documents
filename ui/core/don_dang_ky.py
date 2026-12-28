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
FORM_TYPES = {'dat_o': ('Đất ở', 'WORD_DAT_O'), 'nn1': ('Nông nghiệp 1 thửa', 'WORD_NN_1_THUA'),
       'nnN': ('Nông nghiệp nhiều thửa', 'WORD_NN_NHIEU_THUA')}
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
ORIGIN_OPTIONS = (*validate.NGUON_GOC_DANH_SACH, '-/-')
MIME_DOCX = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'


def _word_form_module():
    """Module scripts/don_word.py (tách từ Bước 3 khi gỡ Bước 3, 16/11/2026): replace_placeholders, create_land_table, remaining_placeholders, safe_filename, Kính gửi /
    địa danh theo địa bàn (default_addressee, default_place, dat_kinh_gui, thay_doan)."""
    import don_word
    return don_word


def form_label(ma):
    return FORM_TYPES[ma][0]


def _compact(v):
    """Ô nhập → chuỗi NFC gộp khoảng trắng; None / NaN (ô trống của bảng) → ''."""
    if v is None or (isinstance(v, float) and v != v):
        return ''
    return ' '.join(config.nfc(str(v)).split())


def _or_blank(v, cho=BLANK_LONG):
    return _compact(v) or cho


def _land_code(v):
    """Mã loại đất gõ tay viết thường ('ont') → chữ hoa; mã ghép bỏ khoảng trắng quanh dấu + như GCN ('odt + cln' → 'ODT+CLN');
    chữ khác ('Đất ở + vườn') giữ nguyên."""
    s = _compact(v)
    phan = [p.strip() for p in s.split('+')]
    return '+'.join(phan).upper() if all(re.fullmatch(r'[A-Za-z]{2,4}', p) for p in phan) else s


def _start_date_text(v):
    """Ô Sử dụng từ thời điểm: chữ (năm '1993', gõ tự do) giữ nguyên; ngày chọn trên lịch (date) → '15/10/1993'."""
    return v.strftime('%d/%m/%Y') if isinstance(v, date) else v


def _parse_area(v):
    """Chữ diện tích → Decimal / None — cùng cách đọc với Bước 3 (don_word.so_dien_tich)."""
    return _word_form_module().so_dien_tich(_compact(v))


def _format_area(x):
    """Decimal → chữ diện tích một chữ số thập phân, dấu phẩy ('300,0') — hướng dẫn (6) của mẫu đơn PL01 (don_word.in_dien_tich)."""
    return _word_form_module().in_dien_tich(x)


def _area_text(v):
    """Ô diện tích → chữ in: số → _format_area; chữ khác giữ nguyên; trống → ''."""
    x = _parse_area(v)
    return _format_area(x) if x is not None else _compact(v)


def _shared_private_areas(tong, chung):
    """(chữ diện tích sử dụng chung, sử dụng riêng) của dòng "c) Diện tích" (16/11/2026, PL01). Ô Sử dụng chung trống → chung để dòng
    chấm, riêng = cả thửa (như trước); có số → riêng = tổng − chung; không tính được (thiếu tổng, chữ, chung lớn hơn tổng) → riêng chấm."""
    xt, xc = _parse_area(tong), _parse_area(chung)
    if not _compact(chung):
        return BLANK_SHARED, (_format_area(xt) if xt is not None else _compact(tong)) or BLANK_NARROW
    if xt is None or xc is None or xc > xt:
        return _area_text(chung) or BLANK_SHARED, BLANK_NARROW
    return _format_area(xc), _format_area(xt - xc)


_TERM_DATE_RE = re.compile(r'(?:đến\s+ngày\s*)?(\d{1,2})\s*[/.-]\s*(\d{1,2})\s*[/.-]\s*(\d{4})', re.I)


def _term_text(v):
    """Ô Thời hạn đề nghị → chữ in theo hướng dẫn (8) của PL01: một ngày ("15/10/2043", "đến ngày 15/10/2043") → "đến ngày 15/10/2043";
    "Lâu dài", "-/-", chữ khác giữ nguyên."""
    s = _compact(v)
    m = _TERM_DATE_RE.fullmatch(s)
    return f'đến ngày {int(m.group(1)):02d}/{int(m.group(2)):02d}/{m.group(3)}' if m else s


def _birth_year(v):
    """Ô Năm sinh: ngày sinh đủ (dd/mm/yyyy của mã QR thẻ) → năm; chữ khác giữ nguyên."""
    s = _compact(v)
    m = re.fullmatch(r'\d{1,2}[/.-]\d{1,2}[/.-](\d{4})', s)
    return m.group(1) if m else s


def _printed_name(d):
    """Họ tên trên Thông báo kết quả theo hướng dẫn (2) của PL01: chữ in hoa + năm sinh ("NGUYỄN VĂN A, năm sinh: 1970"); không có năm
    sinh → chỉ họ tên. (Đơn: mẫu Word có sẵn "năm sinh: {{NAM_SINH}}".)"""
    ns = _birth_year(d.get('nam_sinh'))
    ten = _or_blank(d.get('ho_ten')).upper()
    return f'{ten}, năm sinh: {ns}' if ns else ten


def default_addressee(xa_moi=None):
    """Chữ sau "Kính gửi:" của đơn — như Bước 3 (don_word.kinh_gui_mac_dinh): config.DIA_CHI_2_CAP có xã mới ('Xã Cẩm Lý') → 'Ủy ban
    nhân dân xã Cẩm Lý'; không có → chữ sẵn trong mẫu đất ở ('Ủy ban nhân dân phường Việt Yên'); mẫu không đọc được → ''.
    xa_moi (chuỗi, kể cả ''): xã mới của địa bàn truyền thẳng thay cho địa bàn đang chọn — máy chủ trung tâm (bản web)."""
    noi_nhan = _word_form_module().kinh_gui_mac_dinh() if xa_moi is None else _word_form_module().kinh_gui_tu(xa_moi)
    if noi_nhan:
        return noi_nhan
    try:
        for p in Document(config.WORD_DAT_O).paragraphs:
            if p.text.strip().startswith('Kính gửi'):
                return p.text.split(':', 1)[-1].strip()
    except Exception:  # noqa: BLE001 — mẫu thiếu / hỏng: create_form báo lỗi rõ khi điền
        pass
    return ''


def default_place():
    """Địa danh dòng ký của đơn — như Bước 3 (don_word.dia_danh_mac_dinh): tên có dấu của xã / phường đang làm."""
    return _word_form_module().dia_danh_mac_dinh()


def land_types(mau):
    """[(mã, tên)] cho ô Mục đích sử dụng theo thứ tự của data/templates/reference/land-classification-codes.json: mẫu nông nghiệp →
    mọi mã nhóm đất nông nghiệp (NNP); mẫu đất ở → ONT, ODT (mẫu in "Đất ở (<mã>)") rồi các mã NNP — ô chọn được nhiều mã, đất ở +
    vườn in "Đất ở (ODT+CLN)" (10/11/2026, người dùng yêu cầu). File thiếu / hỏng → [] (ô vẫn gõ tay được mã)."""
    try:
        cay = json.loads(Path(config.LAND_CODES_JSON).read_text(encoding='utf-8'))['landClassificationCodes']['A']['categories']
    except (OSError, ValueError, KeyError, TypeError):
        return []

    def nhom(ma_nhom):
        out = []

        def di(n):
            if isinstance(n, dict):
                if isinstance(n.get('code'), str) and isinstance(n.get('name'), str):
                    out.append((n['code'], n['name']))
                for v in (n.get('subitems') or {}).values():
                    di(v)

        for c in cay.values() if isinstance(cay, dict) else []:
            if isinstance(c, dict) and c.get('code') == ma_nhom:
                for v in (c.get('items') or {}).values():
                    di(v)
        return out

    nn = nhom('NNP')
    return [*((m, t) for m, t in nhom('PNN') if m in validate.DAT_O), *nn] if mau == 'dat_o' else nn


def default_land_type(mau, xa_moi=None):
    """Mã chọn sẵn ở ô Mục đích sử dụng: mẫu đất ở theo cấp của xã mới trong config.DIA_CHI_2_CAP (xã → ONT, phường → ODT); còn lại
    None (người nhập chọn). xa_moi (chuỗi): xã mới truyền thẳng thay cho địa bàn đang chọn — máy chủ trung tâm (bản web)."""
    if mau != 'dat_o':
        return None
    if xa_moi is None:
        xa_moi = (config.dia_chi_2_cap() or {}).get('xa_moi')
    cap = (xa_moi or '').split(' ')[0].lower()
    return {'xã': 'ONT', 'phường': 'ODT'}.get(cap)


PREFILLED_FIELDS = ('dia_chi', 'thoi_han', 'nguon_goc')


def entered_parcels(d):
    """Các dòng của bảng thửa (mẫu nhiều thửa) đã nhập: có ít nhất một ô có chữ NGOÀI các ô trang điền sẵn cho mọi dòng (PREFILLED_FIELDS) —
    địa chỉ thôn đang chọn (11/11/2026, người dùng: "sao cột địa chỉ vẫn chưa tự fill vào vậy"), thời hạn + nguồn gốc mặc định (20/11/2026,
    người dùng: "bên nhiều thửa chưa điền sẵn thời hạn…"). Dòng chỉ có các ô đó là dòng chưa nhập — không vào đơn, không tính vào tổng
    số thửa."""
    return [t for t in (d.get('cac_thua') or []) if any(_compact(v) for k, v in t.items() if k not in PREFILLED_FIELDS)]


def _set_documents(doc, giay_to):
    """Các dòng (1), (2), (3) ngay dưới "3. Những giấy tờ nộp kèm theo": ô có chữ → "(i) <chữ>", ô trống → "(i)" + dòng chấm."""
    thay_doan = _word_form_module().thay_doan
    ps = doc.paragraphs
    i0 = next((i for i, p in enumerate(ps) if p.text.strip().startswith('3. Những giấy tờ')), None)
    if i0 is None:
        return
    for p in ps[i0 + 1:]:
        m = re.match(r'\s*\((\d)\)', p.text)
        if not m:
            break
        k = int(m.group(1))
        v = _compact(giay_to[k - 1]) if k <= len(giay_to) else ''
        thay_doan(p, f'({k}) {v}' if v else f'({k}){DOTTED_LINE}')


def _rust_defaults(d):
    """Tham số (Kính gửi, địa danh, hôm nay) cho bản Rust: hai giá trị theo địa bàn chỉ lấy khi ô trống, như bản Python."""
    return '' if d.get('kinh_gui') else default_addressee(), '' if d.get('dia_danh') else default_place(), today()


def _rust_fields(d):
    return {k: v for k, v in d.items() if k not in ('chu_ky', 'anh_cccd')}


def _rust_form(m, mau, d):
    tep = Path(getattr(config, FORM_TYPES[mau][1]))
    return m.don_tao(tep.read_bytes(), tep.name, mau, _rust_fields(d), *_rust_defaults(d), d.get('chu_ky') or None,
                     [a for a in (d.get('anh_cccd') or ()) if a]) if tep.is_file() else None


def _rust_notice(m, mau, d, tb=None):
    return m.tb_tao(mau, _rust_fields(d), tb or {}, *_rust_defaults(d))


@loi_rust_tep.chon(_rust_form)
def create_form(mau, d):
    """Điền mẫu `mau` ('dat_o' / 'nn1' / 'nnN') bằng các ô nhập `d` → Document. d: ho_ten, nam_sinh (ô {{NAM_SINH}} của mẫu — PL01 (2)),
    cccd, dia_chi, dien_thoai, email, giay_to
    (chữ dòng (1), (2), (3)); kinh_gui, dia_danh, ngay (date) thiếu → theo địa bàn (default_addressee, default_place) và hôm nay —
    trang không có ô cho ba thứ này, test truyền giá trị cố định; mẫu một thửa thêm thua, to, dia_chi_thua, dien_tich, loai_dat (mã,
    mã ghép 'ODT+CLN' hay chữ gõ tay), dt_chung (diện tích sử dụng chung — riêng = tổng − chung), thoi_diem (chữ — năm — hoặc date → dd/mm/yyyy), thoi_han, nguon_goc; mẫu nhiều thửa thêm
    cac_thua [{thua, to, dia_chi, dien_tich, loai_dat, thoi_han, nguon_goc}]. chung_quyen (mọi mẫu, 27/11/2026): None = không chung quyền
    (đơn như cũ); danh sách (kể cả rỗng) [{ho_ten, nam_sinh, loai_giay_to, so_giay_to, ngay_cap, noi_cap, dia_chi}] → thêm trang Mẫu số 15a
    đã điền (khổ ngang) sau đơn, trước trang CCCD (_add_co_ownership_page).
    Họ tên in hoa như Bước 3; ô trống → dòng chấm (cả hộp thư điện tử — người dùng 10/11/2026: "phần hộp thư thiếu ....", Bước 3 để trống; ô bảng nhiều thửa để trống). Thiếu mẫu, hay mẫu
    còn ô {{…}} không có trong danh sách (mẫu bị sửa thêm ô) → ValueError."""
    b3 = _word_form_module()
    tep = Path(getattr(config, FORM_TYPES[mau][1]))
    if not tep.is_file():
        raise ValueError(f'Thiếu mẫu Word "{tep.name}" trong data/templates/word/')
    doc = Document(tep)
    ngay = d.get('ngay') or today()
    dia_danh = _or_blank(d.get('dia_danh') or default_place(), BLANK_SHORT)
    data = {'{{HO_TEN}}': _or_blank(d.get('ho_ten'), BLANK_NAME).upper(), '{{NAM_SINH}}': _birth_year(d.get('nam_sinh')) or BLANK_BIRTH_YEAR, '{{SO_CCCD}}': _or_blank(d.get('cccd'), BLANK_ID_CARD), '{{DIA_CHI_CHU}}': _or_blank(d.get('dia_chi')),
            '{{DIEN_THOAI}}': _or_blank(d.get('dien_thoai'), BLANK_PHONE), '{{EMAIL}}': _or_blank(d.get('email'), BLANK_EMAIL), '{{DIA_DANH}}': dia_danh,
            '{{NGAY}}': b3.so_ngay(ngay.day), '{{THANG}}': b3.so_thang(ngay.month), '{{NAM}}': str(ngay.year)}
    ds = entered_parcels(d) if mau == 'nnN' else []
    if mau == 'nnN':
        data['{{SO_LUONG_THUA}}'] = str(len(ds)) if ds else BLANK_SHORT
    else:
        chung, rieng = _shared_private_areas(d.get('dien_tich'), d.get('dt_chung'))
        data.update({'{{SO_THUA}}': _or_blank(d.get('thua'), BLANK_SHORT), '{{SO_TO}}': _or_blank(d.get('to'), BLANK_SHORT),
                     '{{DIA_CHI_THUA}}': _or_blank(d.get('dia_chi_thua')), '{{DIEN_TICH}}': _area_text(d.get('dien_tich')) or BLANK_NARROW,
                     '{{DT_CHUNG}}': chung, '{{DT_RIENG}}': rieng, '{{DT_QUAN_LY}}': BLANK_NARROW,
                     '{{LOAI_DAT}}': _land_code(d.get('loai_dat')) or BLANK_NARROW,
                     '{{THOI_DIEM}}': _or_blank(_start_date_text(d.get('thoi_diem')), BLANK_NARROW),
                     '{{THOI_HAN}}': _term_text(d.get('thoi_han')) or BLANK_SHORT, '{{NGUON_GOC}}': _or_blank(d.get('nguon_goc'))})
    if d.get('chu_ky'):
        _drop_blank_paragraphs(doc)
    b3.dat_kinh_gui(doc, _or_blank(d.get('kinh_gui') or default_addressee()))
    _set_documents(doc, list(d.get('giay_to') or []))
    b3.replace_placeholders(doc, data)
    b3.chuan_dong_ngay(doc)                # dòng địa danh, ngày tháng năm của khối ký: nghiêng cả dòng, không đậm (thể thức văn bản hành chính)
    if mau == 'nnN':
        b3.create_land_table(doc, [{'so_thua': _compact(t.get('thua')), 'so_to': _compact(t.get('to')), 'dia_chi': _compact(t.get('dia_chi')),
                                    'dien_tich': _area_text(t.get('dien_tich')), 'loai_dat': _land_code(t.get('loai_dat')),
                                    'thoi_han': _term_text(t.get('thoi_han')), 'nguon_goc': _compact(t.get('nguon_goc'))} for t in ds],
                             ngay.day, ngay.month, ngay.year, place=dia_danh, address_color=None)
        _landscape_parcel_table(doc)
    con = b3.remaining_placeholders(doc)
    if con:
        raise ValueError(f'Mẫu "{tep.name}" còn ô chưa điền được: {", ".join(sorted(con))}')
    cq = d.get('chung_quyen')
    if cq is not None:
        _add_co_ownership_page(doc, cq, dia_danh, ngay)
    if d.get('chu_ky'):
        _place_signature(doc, d['chu_ky'], _compact(d.get('ho_ten')).upper())
    cccd = [a for a in (d.get('anh_cccd') or ()) if a]
    if cccd:
        nhieu = len(doc.sections) > 1       # sau trang khổ ngang (Danh sách các thửa đất, trang 15a): trang CCCD là phần khổ của đơn,
        if nhieu:                           # phần mới đã sang trang sẵn
            _end_section(doc, deepcopy(doc.sections[0]._sectPr))
        _add_id_card_page(doc, cccd, ngat=not nhieu)
    return doc


SIGNATURE_HEIGHT_MM = 15          # chiều cao ảnh chữ ký trên đơn
ID_CARD_WIDTH_MM = 85.6          # CCCD in đúng cỡ thật


def _drop_blank_paragraphs(doc, toi_da=3):
    """Đơn có chữ ký: bỏ tối đa toi_da đoạn trống (không chữ, không ảnh) phía trên mục "1. Người sử dụng đất" — ảnh chữ ký + họ tên cao
    ~20 mm, ba dòng trống của mẫu ~24 mm: đơn một thửa vừa một trang A4 như khi chưa có chữ ký."""
    bo = []
    for p in doc.paragraphs:
        if p.text.strip().startswith('1.'):
            break
        if not p.text.strip() and not p._p.findall('.//' + qn('w:drawing')) and not p._p.findall('.//' + qn('w:br')):
            bo.append(p)
    for p in bo[1:1 + toi_da]:              # giữ đoạn trống đầu tiên (ngay dưới quốc hiệu)
        p._p.getparent().remove(p._p)


def _add_signature(o, png, ten, thut=None):
    """Ảnh chữ ký rồi họ tên, canh giữa; thut: thụt trái của khối ký trong ô (khối ký cuối bảng thửa nằm nửa phải trang)."""
    p = o.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.left_indent = thut
    p.paragraph_format.space_before = Mm(1)
    p.paragraph_format.space_after = Mm(0)
    p.add_run().add_picture(io.BytesIO(png), height=Mm(SIGNATURE_HEIGHT_MM))
    if ten:
        q = o.add_paragraph()
        q.alignment = WD_ALIGN_PARAGRAPH.CENTER
        q.paragraph_format.left_indent = thut
        q.paragraph_format.space_after = Mm(0)
        q.add_run(ten).bold = True


def _place_signature(doc, png, ten):
    """Ảnh chữ ký + họ tên in hoa dưới khối "Người kê khai … (Ký[,| và] ghi rõ họ tên…)" (ô phải của bảng ký cuối trang đơn); mẫu nhiều thửa
    thêm ở khối ký cuối bảng Danh sách các thửa đất — canh giữa, cùng thụt trái với khối đó (don_word.KHOI_KY_THUT_MM) nên chữ
    ký nằm ngay dưới, thẳng tâm với "Người kê khai"."""
    for t in doc.tables:
        for o in (c for r in t.rows for c in r.cells):
            if 'ghi rõ họ tên' in o.text and not any(x.tag == qn('w:drawing') for x in o._tc.iter()):
                _add_signature(o, png, ten, o.paragraphs[0].paragraph_format.left_indent)
                break


def _add_id_card_page(doc, anh, ngat=True):
    """Trang cuối: các mặt thẻ (bytes JPEG) đúng cỡ thật, giữa trang, cách nhau 12 mm. ngat=False: phần (section) mới vừa mở đã sang
    trang (sau trang 15a) — không thêm ngắt trang."""
    if ngat:
        p = doc.add_paragraph()
        p.add_run().add_break(WD_BREAK.PAGE)
    for i, a in enumerate(anh):
        q = doc.add_paragraph()
        q.alignment = WD_ALIGN_PARAGRAPH.CENTER
        q.paragraph_format.space_before = Mm(12 if i else 6)
        q.paragraph_format.space_after = Mm(0)
        q.add_run().add_picture(io.BytesIO(a), width=Mm(ID_CARD_WIDTH_MM))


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
    """Đường dẫn mẫu 15a: cùng thư mục với ba mẫu đơn (config.WORD_DAT_O)."""
    return Path(config.WORD_DAT_O).parent / CO_OWNERSHIP_TEMPLATE


def entered_members(ds):
    """Các dòng thành viên đã nhập (có chữ ở ít nhất một ô) — dòng trống không vào trang 15a."""
    return [t for t in (ds or []) if any(_compact(t.get(k)) for k in CO_OWNER_FIELDS)]


def _end_section(doc, moi):
    """Kết thúc phần (section) đang ở cuối tài liệu tại đây (phần sau sang trang mới) và cho phần sau thuộc tính `moi` (w:sectPr):
    sectPr của thân chuyển vào đoạn cuối — đoạn trống có sẵn, không có (ba mẫu đơn kết thúc bằng bảng ký) thì một đoạn mới cao 1 pt cho
    khỏi đẩy trang đơn đã kín sang trang sau; thân nhận `moi`."""
    body = doc.element.body
    cu = body.sectPr
    cuoi = cu.getprevious()
    if (cuoi is None or cuoi.tag != _P or ''.join(cuoi.itertext()).strip() or cuoi.find('.//' + qn('w:drawing')) is not None
            or cuoi.find('.//' + qn('w:br')) is not None or cuoi.find(f'{qn("w:pPr")}/{qn("w:sectPr")}') is not None):
        p = doc.add_paragraph()
        p.paragraph_format.space_before = p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.line_spacing = Pt(1)
        cuoi = p._p
    body.remove(cu)
    cuoi.set_sectPr(cu)
    body.append(moi)


# Trang DANH SÁCH CÁC THỬA ĐẤT của mẫu nhiều thửa khổ ngang (27/11/2026, người dùng: "Sửa bảng DANH SÁCH CÁC THỬA ĐẤT sang khổ ngang"):
# đoạn ngắt trang trước tiêu đề thành chỗ ngắt phần (section) — trang đơn giữ khổ của mẫu, trang danh sách là phần riêng cùng cỡ giấy xoay
# ngang, lề LANDSCAPE_MARGIN_MM; bảng giãn hết bề ngang, độ rộng cột theo nội dung (PARCEL_COLUMN_RATIOS — STT, Thửa, Tờ hẹp; Địa chỉ, Nguồn gốc rộng),
# tiêu đề cột bỏ các chỗ xuống dòng ép sẵn cho cột hẹp khổ dọc; khối ký vẫn ở nửa phải trang.
LANDSCAPE_MARGIN_MM = 20
PARCEL_COLUMN_RATIOS = (5, 8, 8, 24, 9, 9, 12, 25)     # Số thứ tự, Thửa, Tờ, Địa chỉ, Diện tích, Mục đích, Thời hạn, Nguồn gốc (%)


def _landscape_parcel_table(doc):
    """Đưa trang Danh sách các thửa đất (create_land_table) sang phần khổ ngang. Không thấy tiêu đề / bảng (mẫu bị sửa) → để nguyên."""
    body = doc.element.body
    tieu_de = next((p for p in body.iterchildren(_P) if ''.join(p.itertext()).strip().startswith('DANH SÁCH CÁC THỬA')), None)
    bang = body.findall(_TBL)
    if tieu_de is None or not bang or body.index(bang[-1]) < body.index(tieu_de):
        return
    truoc = tieu_de.getprevious()
    ngat = [br for br in truoc.iter(qn('w:br')) if br.get(qn('w:type')) == 'page'] if truoc is not None and truoc.tag == _P else []
    if ngat and not ''.join(truoc.itertext()).strip():
        for br in ngat:                                  # đoạn chỉ có ngắt trang → chính nó mang chỗ ngắt phần
            r = br.getparent()
            r.remove(br)
            if r.tag == _R and not len([x for x in r if x.tag != qn('w:rPr')]):
                r.getparent().remove(r)
        p = truoc
    else:
        p = OxmlElement('w:p')
        tieu_de.addprevious(p)
    goc = body.sectPr
    p.set_sectPr(deepcopy(goc))
    s = doc.sections[-1]
    rong, cao = s.page_width, s.page_height
    s.orientation = WD_ORIENT.LANDSCAPE
    s.page_width, s.page_height = max(rong, cao), min(rong, cao)
    s.left_margin = s.right_margin = s.top_margin = s.bottom_margin = Mm(LANDSCAPE_MARGIN_MM)
    rong_dung = s.page_width - 2 * Mm(LANDSCAPE_MARGIN_MM)
    t = doc.tables[-1]
    t.autofit = False
    cot = [int(rong_dung * x / 100) for x in PARCEL_COLUMN_RATIOS]
    for c, w in zip(t._tbl.tblGrid.gridCol_lst, cot):
        c.w = w
    for hang in t.rows[:-1]:
        for o, w in zip(hang.cells, cot):
            o.width = w
    t.rows[-1].cells[0].width = sum(cot)
    for o in t.rows[0].cells:                           # tiêu đề cột: bỏ xuống dòng ép sẵn cho cột hẹp khổ dọc
        for p_ in o.paragraphs:
            if p_.runs:
                chu = ' '.join(p_.text.split())
                for r in p_.runs[1:]:
                    r._r.getparent().remove(r._r)
                p_.runs[0].text = chu
    for p_ in t.rows[-1].cells[0].paragraphs:           # khối ký: nửa phải trang
        if p_.paragraph_format.left_indent is not None:
            p_.paragraph_format.left_indent = Emu(int(rong_dung / 2))


def _write_co_owner_cell(o, chu):
    """Ô bảng 15a: bỏ các run sẵn có (run trống của LibreOffice), ghi `chu` bằng định dạng dấu đoạn của ô (Times New Roman 14 của mẫu)."""
    p = o.paragraphs[0]
    for r in p._p.findall(_R):
        p._p.remove(r)
    if chu:
        r = p.add_run(chu)
        ppr = p._p.pPr
        rpr = ppr.find(qn('w:rPr')) if ppr is not None else None
        if rpr is not None:
            r._r.insert(0, deepcopy(rpr))


def _add_co_ownership_page(doc, ds, dia_danh, ngay):
    """Chép trang 15a đã điền vào cuối `doc` (phần khổ ngang mới). ds: [{ho_ten, nam_sinh, loai_giay_to, so_giay_to, ngay_cap, noi_cap,
    dia_chi}] (dòng trống bỏ qua). Thiếu mẫu → ValueError."""
    tep = co_ownership_template_path()
    if not tep.is_file():
        raise ValueError(f'Thiếu mẫu Word "{tep.name}" trong data/templates/word/')
    m = Document(tep)
    if len(m.tables) < 2 or len(m.tables[0].rows) < 4 or len(m.tables[0].columns) < 1 + len(CO_OWNER_FIELDS):
        raise ValueError(f'Mẫu "{tep.name}" không đúng bố cục Mẫu số 15a (bảng thành viên + khối ký)')
    for p in m.paragraphs:                               # ô "Sử dụng chung thửa đất: □" — ô đầu tiên của đoạn
        r = next((r for r in p.runs if '□' in r.text), None)
        if r is not None:
            r.text = r.text.replace('□', CHECK_MARK, 1)
            break
    bang = m.tables[0]
    ds = entered_members(ds)
    mau_dong = bang.rows[-1]._tr
    for _ in range(len(ds) - (len(bang.rows) - 3)):          # 3 dòng tiêu đề; mẫu có 8 dòng sẵn
        tr = deepcopy(mau_dong)
        bang._tbl.append(tr)
        _write_co_owner_cell(bang.rows[-1].cells[0], str(len(bang.rows) - 3))
    for dong, t in zip(bang.rows[3:], ds):
        gt = {**{k: _compact(t.get(k)) for k in CO_OWNER_FIELDS}, 'ho_ten': _compact(t.get('ho_ten')).upper(), 'nam_sinh': _birth_year(t.get('nam_sinh'))}
        for o, k in zip(dong.cells[1:], CO_OWNER_FIELDS):
            _write_co_owner_cell(o, gt[k])
    tpr = bang._tbl.tblPr                                   # viền cả bảng thay viền từng ô của LibreOffice
    for tc in bang._tbl.iter(qn('w:tc')):
        for v in tc.findall(f'{qn("w:tcPr")}/{qn("w:tcBorders")}'):
            v.getparent().remove(v)
    vien = OxmlElement('w:tblBorders')
    for canh in ('top', 'left', 'bottom', 'right', 'insideH', 'insideV'):
        vien.append(OxmlElement(f'w:{canh}', {qn('w:val'): 'single', qn('w:sz'): '4', qn('w:space'): '0', qn('w:color'): '000000'}))
    sau = tpr.find(qn('w:tblLayout'))
    if sau is not None:
        sau.addprevious(vien)
    else:
        tpr.append(vien)
    ky = next((p for o in (c for r in m.tables[1].rows for c in r.cells) for p in o.paragraphs if 'ngày' in p.text), None)
    if ky is not None:                                       # "………………… , ngày … tháng … năm 2026" (trước chỗ xuống dòng đầu)
        truoc = []
        for r in ky.runs:
            if r._r.find(qn('w:br')) is not None:
                break
            truoc.append(r)
        if truoc:
            truoc[0].text = f'{dia_danh}, ngày {_word_form_module().so_ngay(ngay.day)} tháng {_word_form_module().so_thang(ngay.month)} năm {ngay.year}'
            for r in truoc[1:]:
                r.text = ''
    khoang = m.styles.element.find(f'{qn("w:style")}[@{qn("w:styleId")}="Normal"]/{qn("w:pPr")}/{qn("w:spacing")}')
    if khoang is not None:                                   # Normal của đơn khác Normal của mẫu 15a
        for p in m.element.body.iter(_P):
            ppr = p.get_or_add_pPr()
            if ppr.spacing is None:
                ppr._insert_spacing(deepcopy(khoang))
    body = doc.element.body
    _end_section(doc, deepcopy(m.element.body.sectPr))
    for el in list(m.element.body):
        if el.tag != qn('w:sectPr'):
            body.sectPr.addprevious(el)


def form_filename(mau, d):
    """Tên file Word tải về, như Bước 3: Don_<tên>_To<tờ>_Thua<thửa>.docx (một thửa) / Don_<tên>_<n>_thua.docx (nhiều thửa)."""
    sf = _word_form_module().safe_filename
    ten = sf(_compact(d.get('ho_ten'))) or 'dang_ky'
    if mau == 'nnN':
        return f'Don_{ten}_{len(entered_parcels(d))}_thua.docx'
    to, thua = sf(_compact(d.get('to'))), sf(_compact(d.get('thua')))
    return f'Don_{ten}_To{to}_Thua{thua}.docx' if to and thua else f'Don_{ten}.docx'


def docx_bytes(doc):
    b = io.BytesIO()
    doc.save(b)
    return b.getvalue()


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


def authority_lines(kinh_gui):
    """'Ủy ban nhân dân xã Cẩm Lý' → ('ỦY BAN NHÂN DÂN', 'XÃ CẨM LÝ') — hai dòng tên cơ quan ở góc trái thông báo; chữ khác → (chữ in hoa, '')."""
    s = _compact(kinh_gui)
    m = re.match(r'(?i)(?:ủy|uỷ) ban nhân dân\s+(.+)', s)
    return ('ỦY BAN NHÂN DÂN', m.group(1).upper()) if m else (s.upper(), '')


def submitted_documents(d):
    """Các giấy tờ nộp kèm đã ghi ở mục 3 của đơn (bỏ ô trống)."""
    return [x for x in (_compact(v) for v in (d.get('giay_to') or [])) if x]


def default_confirmation(d, ngay_dk):
    """Nội dung xác nhận (6) khi ô để trống — hướng dẫn (6) của mẫu: thời điểm đăng ký, thành phần hồ sơ đã nộp, tình trạng tranh chấp."""
    gt = '; '.join(['Đơn đăng ký đất đai', *submitted_documents(d)])
    return '\n'.join([f'- Thời điểm đăng ký đất đai: ngày {ngay_dk}.', f'- Thành phần hồ sơ đã kê khai, nộp để đăng ký: {gt}.',
                      '- Tình trạng tranh chấp: không có tranh chấp.'])


def _purpose_text(mau, ma):
    """Mục đích in trên thông báo — như đơn: mẫu đất ở "Đất ở (ONT)", mẫu nông nghiệp in mã."""
    ma = _land_code(ma)
    return (f'Đất ở ({ma})' if mau == 'dat_o' else ma) if ma else ''


def _notice_paragraph(cho, manh=(), canh=None, thut=0.0, truoc=0, sau=3, dong=1.15, co=NOTICE_FONT_SIZE):
    """Một đoạn của thông báo (cho: Document / ô bảng): manh = [(chữ, đậm, nghiêng)]; khoảng cách, giãn dòng, thụt dòng đầu (mm) ghi thẳng
    vào đoạn và cỡ chữ vào từng run — form_html đọc ở đó, không đọc kiểu Normal."""
    p = cho.add_paragraph()
    pf = p.paragraph_format
    pf.alignment = canh
    pf.space_before, pf.space_after, pf.line_spacing = Pt(truoc), Pt(sau), dong
    if thut:
        pf.first_line_indent = Mm(thut)
    for chu, dam, nghieng in manh:
        r = p.add_run(chu)
        r.bold, r.italic, r.font.size = dam or None, nghieng or None, Pt(co)
    return p


def _drop_first_cell_paragraph(o):
    """Đoạn trống sẵn của ô bảng mới (python-docx tạo một đoạn mỗi ô) — xóa để ô chỉ còn các đoạn tự thêm."""
    p0 = o.paragraphs[0]
    p0._p.getparent().remove(p0._p)


def _borderless_table(doc, rong_mm):
    t = doc.add_table(rows=1, cols=len(rong_mm))
    t.autofit = False
    for c, w in zip(t.columns, rong_mm):
        c.width = Mm(w)
        for o in c.cells:
            o.width = Mm(w)
    return t


@loi_rust_tep.chon(_rust_notice)
def create_notice(mau, d, tb=None):
    """THÔNG BÁO KẾT QUẢ ĐĂNG KÝ ĐẤT ĐAI — dựng ở mức trình bày lớn nhất vừa một trang A4 (NOTICE_LAYOUTS); không mức nào vừa thì mức lớn nhất
    vừa hai trang (một tờ in hai mặt), không có thì mức nhỏ nhất. Tham số như _build_notice."""
    hai = None
    for muc in NOTICE_LAYOUTS:
        doc = _build_notice(mau, d, tb, muc)
        trang = _estimated_height_mm(doc) / (PAGE_TEXT_HEIGHT_MM * PAGE_FIT_THRESHOLD)
        if trang <= 1:
            return doc
        if hai is None and trang <= 2:
            hai = doc
    return hai or doc


def _build_notice(mau, d, tb, muc_tb):
    """THÔNG BÁO KẾT QUẢ ĐĂNG KÝ ĐẤT ĐAI của đơn `d` (cùng dict create_form nhận; mẫu 'dat_o' / 'nn1' / 'nnN') → Document.
    tb: so (số thông báo — trống: chừa chỗ viết tay), ngay (date ký thông báo — thiếu: hôm nay), ngay_dk (chữ ngày đăng ký trong nội dung
    xác nhận mặc định — thiếu: ngày ký), xac_nhan (nội dung xác nhận (6), mỗi dòng một ý — trống: default_confirmation), noi_nhan (trống:
    DEFAULT_RECIPIENTS); kinh_gui / dia_danh của d như create_form (cơ quan thông báo = nơi nhận đơn)."""
    tb = tb or {}
    co, co_bang, gian, cach, tren_tieu_de, duoi_tieu_de = muc_tb
    b3 = _word_form_module()
    ngay = tb.get('ngay') or today()
    dia_danh = _compact(d.get('dia_danh') or default_place()) or BLANK_SHORT
    cq1, cq2 = authority_lines(d.get('kinh_gui') or default_addressee())
    doc = Document()
    s = doc.sections[0]
    s.page_width, s.page_height = Mm(210), Mm(297)
    s.top_margin, s.bottom_margin, s.left_margin, s.right_margin = Mm(20), Mm(20), Mm(30), Mm(15)
    st = doc.styles['Normal']
    st.font.name, st.font.size = 'Times New Roman', Pt(co)
    st.element.get_or_add_rPr().get_or_add_rFonts().set(qn('w:eastAsia'), 'Times New Roman')
    giua, deu = WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.JUSTIFY

    # đầu văn bản: tên cơ quan + số (trái), quốc hiệu + địa danh, ngày (phải)
    t = _borderless_table(doc, (70, 95))
    trai, phai = t.rows[0].cells
    for o in (trai, phai):
        _drop_first_cell_paragraph(o)
    _notice_paragraph(trai, [(cq1, True, False)], giua, sau=0, dong=1, co=13)
    if cq2:
        _notice_paragraph(trai, [(cq2, True, False)], giua, sau=0, dong=1, co=13)
    _notice_paragraph(trai, [('_' * 10, False, False)], giua, sau=6, dong=0.6, co=13)
    so = _compact(tb.get('so'))
    so = so if '/' in so else f'{so or "      "}/{NOTICE_NUMBER_SUFFIX}'
    _notice_paragraph(trai, [(f'Số: {so}', False, False)], giua, sau=0, dong=1, co=13)
    _notice_paragraph(phai, [('CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM', True, False)], giua, sau=0, dong=1, co=12)
    _notice_paragraph(phai, [('Độc lập - Tự do - Hạnh phúc', True, False)], giua, sau=0, dong=1, co=13)
    _notice_paragraph(phai, [('_' * 26, False, False)], giua, sau=6, dong=0.6, co=13)
    _notice_paragraph(phai, [(f'{dia_danh}, ngày {b3.so_ngay(ngay.day)} tháng {b3.so_thang(ngay.month)} năm {ngay.year}', False, True)],
             giua, sau=0, dong=1, co=13)

    _notice_paragraph(doc, [('THÔNG BÁO KẾT QUẢ ĐĂNG KÝ ĐẤT ĐAI', True, False)], giua, truoc=tren_tieu_de, sau=duoi_tieu_de, co=14)

    def muc(manh, thut=10, sau=None):
        return _notice_paragraph(doc, manh, deu, thut=thut, sau=cach if sau is None else sau, dong=gian, co=co)

    def nhan(chu):
        return (chu, False, False)

    def gt(chu, cho=BLANK_LONG):
        return (_compact(chu) or cho, True, False)

    muc([('1. Thông tin người sử dụng đất, chủ sở hữu tài sản gắn liền với đất, người quản lý đất (1):', True, False)])
    muc([nhan('a) Tên: '), gt(_printed_name(d))])
    muc([nhan('b) Giấy tờ nhân thân/pháp nhân: '), gt(f'CCCD {_compact(d.get("cccd"))}' if _compact(d.get('cccd')) else '', BLANK_ID_CARD)])
    muc([nhan('c) Địa chỉ: '), gt(d.get('dia_chi'))])
    muc([('2. Thông tin về thửa đất đăng ký (2):', True, False)])
    if mau == 'nnN':
        ds = entered_parcels(d)
        muc([nhan('Tổng số thửa đất: '), gt(str(len(ds)) if ds else '', BLANK_SHORT), nhan('; thông tin từng thửa như sau:')])
        _notice_parcel_table(doc, mau, ds, co_bang)
    else:
        chung, rieng = _shared_private_areas(d.get('dien_tich'), d.get('dt_chung'))
        muc([nhan('a) Thửa đất số: '), gt(d.get('thua'), BLANK_SHORT), nhan('; b) Tờ bản đồ số: '), gt(d.get('to'), BLANK_SHORT)])
        muc([nhan('c) Địa chỉ: '), gt(d.get('dia_chi_thua'))])
        muc([nhan('d) Diện tích: '), gt(_area_text(d.get('dien_tich')), BLANK_NARROW), nhan(' m²: sử dụng chung: '), gt(chung, BLANK_NARROW),
             nhan(' m²; sử dụng riêng: '), gt(rieng, BLANK_NARROW), nhan(' m²')])
        muc([nhan('Diện tích quản lý: '), gt('', BLANK_NARROW), nhan(' m²')], thut=14)
        muc([nhan('đ) Đang sử dụng/quản lý vào mục đích: '), gt(_purpose_text(mau, d.get('loai_dat')), BLANK_NARROW), nhan(', từ thời điểm: '),
             gt(_start_date_text(d.get('thoi_diem')), BLANK_NARROW)])
        muc([nhan('e) Thời hạn đề nghị được sử dụng đất (3): '), gt(_term_text(d.get('thoi_han')), BLANK_SHORT)])
        muc([nhan('g) Nguồn gốc sử dụng đất (4): '), gt(d.get('nguon_goc'))])
    muc([('3. Giấy tờ người sử dụng đất, chủ sở hữu tài sản gắn liền với đất, người quản lý đất đã nộp (5):', True, False)])
    for x in submitted_documents(d) or [DOTTED_LINE]:
        muc([nhan(f'- {x}' if x != DOTTED_LINE else x)])
    muc([('4. Nội dung xác nhận của Ủy ban nhân dân cấp xã (6):', True, False)])
    ngay_dk = _compact(tb.get('ngay_dk')) or ngay.strftime('%d/%m/%Y')
    for x in (_compact_lines(tb.get('xac_nhan')) or default_confirmation(d, ngay_dk).split('\n')):
        muc([nhan(x)])
    cuoi = muc([nhan(NOTICE_ITEM5_TEXT)], sau=max(cach * 3, 6))
    cuoi.paragraph_format.keep_with_next = True                 # khối Nơi nhận / ký tên không đứng một mình ở trang sau

    # nơi nhận (trái) + cơ quan ký (phải) — mẫu: "………… (7) (Ký tên đóng dấu)", (7) = UBND cấp xã nơi có đất
    t = _borderless_table(doc, (75, 90))
    trai, phai = t.rows[0].cells
    for o in (trai, phai):
        _drop_first_cell_paragraph(o)
    _notice_paragraph(trai, [('Nơi nhận:', True, True)], sau=0, dong=1, co=12)
    for x in _compact_lines(tb.get('noi_nhan')) or DEFAULT_RECIPIENTS.split('\n'):
        _notice_paragraph(trai, [(x, False, False)], sau=0, dong=1, co=11)
    _notice_paragraph(phai, [(' '.join(x for x in (cq1, cq2) if x), True, False)], giua, sau=0, dong=1, co=13)
    _notice_paragraph(phai, [('(Ký tên, đóng dấu)', False, True)], giua, sau=0, dong=1, co=13)
    _keep_row_together(t.rows[0])
    return doc


def _keep_row_together(hang):
    """Hàng bảng không bị chia đôi qua hai trang (w:cantSplit)."""
    from docx.oxml import OxmlElement
    trPr = hang._tr.get_or_add_trPr()
    trPr.append(OxmlElement('w:cantSplit'))


def _repeat_header_row(hang):
    """Hàng tiêu đề bảng in lại ở đầu trang sau khi bảng sang trang (w:tblHeader)."""
    from docx.oxml import OxmlElement
    hang._tr.get_or_add_trPr().append(OxmlElement('w:tblHeader'))


# ước chiều cao khi in (mm) — Times New Roman: bề ngang chữ theo loại (em), đậm rộng hơn ~8 %, dòng đơn ~1,15 em; xuống dòng theo từ
_EM_MM = 25.4 / 72


def _char_width_em(c):
    if c == ' ':
        return 0.25
    if c.isdigit():
        return 0.5
    if c.isupper():
        return 0.68
    if c.isalpha():
        return 0.46
    return 0.33


def _line_count(runs, rong_mm, thut_mm, co_mac_dinh):
    """Số dòng của các run khi ngắt theo từ trong bề ngang rong_mm (dòng đầu thụt thut_mm)."""
    tu = []                                                   # (bề ngang từ, bề ngang dấu cách sau) theo mm
    for r in runs:
        k = (r.font.size.pt if r.font.size else co_mac_dinh) * _EM_MM * (1.08 if r.bold else 1.0)
        for i, phan in enumerate(r.text.split(' ')):
            if i:
                tu.append((0.0, 0.25 * k))
            if phan:
                tu.append((sum(_char_width_em(c) for c in phan) * k, 0.0))
    so, x, gioi = 1, 0.0, rong_mm - thut_mm
    cho = 0.0
    for w, cach in tu:
        if cach:
            cho += cach
            continue
        if x and x + cho + w > gioi:
            so, x, gioi = so + 1, w, rong_mm
        else:
            x += cho + w
        cho = 0.0
        while x > gioi:                                       # từ dài hơn cả dòng
            so, x = so + 1, x - gioi
            gioi = rong_mm
    return so


def _paragraph_height_mm(p, rong_mm):
    pf = p.paragraph_format
    runs = p.runs
    co = max((r.font.size.pt for r in runs if r.font.size), default=NOTICE_FONT_SIZE)
    thut = pf.first_line_indent.mm if pf.first_line_indent else 0
    so_dong = _line_count(runs, rong_mm, thut, co)
    gian = pf.line_spacing if isinstance(pf.line_spacing, float) else 1.0
    tren = pf.space_before.pt if pf.space_before is not None else 0
    duoi = pf.space_after.pt if pf.space_after is not None else 0
    return so_dong * co * 1.15 * gian * _EM_MM + (tren + duoi) * _EM_MM


def _estimated_height_mm(doc):
    """Ước chiều cao phần thân của thông báo khi in (mm): đoạn theo số dòng (bề ngang chữ / bề ngang dòng), bảng theo ô cao nhất mỗi hàng."""
    from docx.table import Table
    from docx.text.paragraph import Paragraph
    s = doc.sections[0]
    rong = (s.page_width - s.left_margin - s.right_margin) / 36000
    cao = 0.0
    for el in doc.element.body.iterchildren():
        if el.tag == qn('w:p'):
            cao += _paragraph_height_mm(Paragraph(el, doc), rong)
        elif el.tag == qn('w:tbl'):
            for hang in Table(el, doc).rows:
                # lề trong ô mặc định 1,9 mm mỗi bên (Word / LibreOffice)
                cao += max((sum(_paragraph_height_mm(p, max(o.width / 36000 - 3.8, 5)) for p in o.paragraphs) for o in hang.cells), default=0) + 0.6
    return cao


def _compact_lines(v):
    """Ô nhiều dòng → các dòng có chữ (gọn khoảng trắng)."""
    return [x for x in (_compact(s) for s in str(v or '').splitlines()) if x]


def _notice_parcel_table(doc, mau, ds, co=11):
    """Bảng các thửa của thông báo (đơn nhiều thửa): cột như Danh sách các thửa đất của mẫu đơn."""
    cot = ('STT', 'Thửa đất số', 'Tờ bản đồ số', 'Địa chỉ thửa đất', 'Diện tích (m²)', 'Sử dụng vào mục đích',
           'Thời hạn đề nghị được sử dụng đất', 'Nguồn gốc sử dụng đất')
    rong = (9, 13, 13, 27, 16, 18, 20, 49)       # cột nguồn gốc rộng: chữ dài, các cột số ngắn
    t = doc.add_table(rows=1 + max(len(ds), 1), cols=len(cot))
    t.style = doc.styles['Table Grid']
    t.autofit = False
    for c, w in zip(t.columns, rong):
        c.width = Mm(w)
        for o in c.cells:
            o.width = Mm(w)
    giua = WD_ALIGN_PARAGRAPH.CENTER

    def ghi(o, chu, dam=False, canh=giua):
        _drop_first_cell_paragraph(o)
        _notice_paragraph(o, [(chu, dam, False)], canh, sau=0, dong=1, co=co)

    for o, chu in zip(t.rows[0].cells, cot):
        ghi(o, chu, True)
    _repeat_header_row(t.rows[0])
    for i, th in enumerate(ds, 1):
        hang = (str(i), _compact(th.get('thua')), _compact(th.get('to')), _compact(th.get('dia_chi')), _area_text(th.get('dien_tich')),
                _purpose_text(mau, th.get('loai_dat')), _term_text(th.get('thoi_han')), _compact(th.get('nguon_goc')))
        for j, (o, chu) in enumerate(zip(t.rows[i].cells, hang)):
            ghi(o, chu, canh=None if j in (3, 7) else giua)
    if not ds:
        for o in t.rows[1].cells:
            ghi(o, '')
    _notice_paragraph(doc, [], sau=3)


def notice_filename(mau, d):
    """Tên file Word của thông báo: như tên đơn (form_filename), đầu "ThongBao_" thay "Don_"."""
    return 'ThongBao_' + form_filename(mau, d).removeprefix('Don_')


# ---------------------------------------------------------------------------------------------------------------------------------
# Dựng HTML từ file Word đã điền (chỉ phần ba mẫu dùng: đoạn — canh lề, khoảng cách, thụt, run đậm / nghiêng / gạch chân / cỡ chữ, xuống
# dòng, ngắt trang; bảng — kẻ ô Table Grid, gộp ô ngang, độ rộng cột cố định). Chữ luôn đen (Bước 3 tô đỏ địa chỉ trong bảng).
# ---------------------------------------------------------------------------------------------------------------------------------
_P, _TBL, _R = qn('w:p'), qn('w:tbl'), qn('w:r')
_PAGE_BREAK = object()
_ALIGNMENTS = {'center': 'center', 'right': 'right', 'end': 'right', 'both': 'justify', 'distribute': 'justify'}


def _number(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _pt(v, mac_dinh=0.0):
    """Twips (1/20 pt) của thuộc tính XML → pt."""
    x = _number(v)
    return mac_dinh if x is None else x / 20


def _flag_on(rpr, the):
    x = rpr.find(qn(the)) if rpr is not None else None
    return x is not None and x.get(qn('w:val'), 'true') not in ('0', 'false', 'off', 'none')


class _Raw(str):
    """Mảnh HTML dựng sẵn (ảnh) — _paragraph_html không thoát chữ."""


def _drawing_html(dr, part):
    """w:drawing → <img> data URI theo cỡ trong file Word (wp:extent, EMU → mm); không có ảnh / không đọc được → None."""
    blip = dr.find('.//' + qn('a:blip'))
    ext = dr.find('.//' + qn('wp:extent'))
    if blip is None or part is None:
        return None
    try:
        anh = part.related_parts[blip.get(qn('r:embed'))]
        src = f'data:{anh.content_type};base64,{base64.b64encode(anh.blob).decode()}'
    except (KeyError, AttributeError):
        return None
    co = ''
    if ext is not None and _number(ext.get('cx')) and _number(ext.get('cy')):
        co = f'width:{_number(ext.get("cx")) / 36000:.2f}mm;height:{_number(ext.get("cy")) / 36000:.2f}mm;'
    return _Raw(f'<img src="{src}" alt="" style="{co}vertical-align:bottom">')


def _run_parts(r, part=None):
    """Run → [(chữ, CSS)] và _PAGE_BREAK ở chỗ ngắt trang; ảnh (w:drawing) → (_Raw <img>, '')."""
    rpr = r.find(qn('w:rPr'))
    kieu = ''.join(css for bat, css in ((_flag_on(rpr, 'w:b'), 'font-weight:700;'), (_flag_on(rpr, 'w:i'), 'font-style:italic;'),
                                        (_flag_on(rpr, 'w:u'), 'text-decoration:underline;')) if bat)
    sz = _number(rpr.find(qn('w:sz')).get(qn('w:val'))) if rpr is not None and rpr.find(qn('w:sz')) is not None else None
    if sz:
        kieu += f'font-size:{sz / 2:g}pt;'
    out = []
    for c in r:
        if c.tag == qn('w:t'):
            out.append((c.text or '', kieu))
        elif c.tag in (qn('w:br'), qn('w:cr')):
            out.append(_PAGE_BREAK if c.get(qn('w:type')) == 'page' else ('\n', kieu))
        elif c.tag == qn('w:tab'):
            out.append(('\t', kieu))
        elif c.tag == qn('w:noBreakHyphen'):
            out.append(('-', kieu))
        elif c.tag == qn('w:drawing'):
            img = _drawing_html(c, part)
            if img:
                out.append((img, ''))
    return out


def _paragraph_css(p, trong_luoi):
    """CSS của đoạn: canh lề, khoảng cách trước / sau, giãn dòng (mặc định kiểu Normal của mẫu: sau 10 pt, 1,15 dòng; trong bảng kẻ ô:
    0 pt, 1 dòng — như Table Grid), thụt lề."""
    ppr = p.find(qn('w:pPr'))

    def the(t):
        return ppr.find(qn(t)) if ppr is not None else None

    jc, sp, ind = the('w:jc'), the('w:spacing'), the('w:ind')
    canh = _ALIGNMENTS.get(jc.get(qn('w:val')) if jc is not None else '', 'left')
    truoc, sau, dong = 0.0, (0.0 if trong_luoi else 10.0), (1.0 if trong_luoi else 1.15)
    if sp is not None:
        truoc, sau = _pt(sp.get(qn('w:before')), truoc), _pt(sp.get(qn('w:after')), sau)
        if _number(sp.get(qn('w:line'))) and sp.get(qn('w:lineRule'), 'auto') == 'auto':
            dong = _number(sp.get(qn('w:line'))) / 240
    trai = thut = 0.0
    if ind is not None:
        trai = _pt(ind.get(qn('w:left')) or ind.get(qn('w:start')))
        thut = _pt(ind.get(qn('w:firstLine'))) - _pt(ind.get(qn('w:hanging')))
    return (f'text-align:{canh};margin:{truoc:g}pt 0 {sau:g}pt {trai:g}pt;line-height:{max(dong, _MIN_LINE_HEIGHT):.3g};'
            f'text-indent:{thut:g}pt')


def _paragraph_html(p, trong_luoi=False, part=None):
    """Đoạn → [(HTML <p>, có chữ?)] tách tại ngắt trang (w:br type=page): phần đầu thuộc trang đang dựng, mỗi phần sau mở trang mới."""
    kieu = _paragraph_css(p, trong_luoi)
    phan, cur = [], []
    for r in p.iter(_R):
        for m in _run_parts(r, part):
            if m is _PAGE_BREAK:
                phan.append(cur)
                cur = []
            else:
                cur.append(m)
    phan.append(cur)
    out = []
    for x in phan:
        noi = ''.join(t if isinstance(t, _Raw) else f'<span style="{k}">{html.escape(t)}</span>' if k else html.escape(t) for t, k in x if t)
        out.append((f'<p style="{kieu}">{noi or "&nbsp;"}</p>', bool(''.join(t for t, _ in x).strip())))
    return out


def _has_borders(tpr):
    vien = tpr.find(qn('w:tblBorders')) if tpr is not None else None
    return vien is not None and any(v.get(qn('w:val')) not in (None, 'nil', 'none') for v in vien)


_BORDER_SIDES = {'top': 'top', 'left': 'left', 'start': 'left', 'bottom': 'bottom', 'right': 'right', 'end': 'right'}


def _cell_style(tc):
    """Thuộc tính style của <td> theo w:tcPr của ô: cạnh bị tắt viền trong Word (w:tcBorders … val nil / none) → bỏ viền cạnh đó (khối ký
    cuối bảng Danh sách các thửa đất không kẻ khung — don_word.bo_vien_o); w:vAlign center / bottom → chữ giữa / đáy ô theo
    chiều dọc (tiêu đề bảng thửa; mặc định của bản in là sát đỉnh ô). Không có gì → ''."""
    tcpr = tc.find(qn('w:tcPr'))
    if tcpr is None:
        return ''
    vien, doc = tcpr.find(qn('w:tcBorders')), tcpr.find(qn('w:vAlign'))
    bo = sorted({_BORDER_SIDES[c.tag.split('}')[1]] for c in (vien if vien is not None else ())
                 if c.tag.split('}')[1] in _BORDER_SIDES and c.get(qn('w:val')) in ('nil', 'none')})
    kieu = ''.join(f'border-{c}:none;' for c in bo)
    kieu += {'center': 'vertical-align:middle;', 'bottom': 'vertical-align:bottom;'}.get(doc.get(qn('w:val')) if doc is not None else '', '')
    return f' style="{kieu}"' if kieu else ''


def _table_html(tbl, part=None):
    """Bảng → <table>: kẻ ô khi kiểu Table Grid hoặc có viền; tblLayout fixed → độ rộng cột theo tblGrid (%), không thì trình duyệt tự
    co (như Word tự khớp); gộp ô ngang (gridSpan) → colspan; viền riêng / canh dọc của ô (tcBorders nil, vAlign) → style của <td> (_cell_style)."""
    tpr = tbl.find(qn('w:tblPr'))
    kieu = tpr.find(qn('w:tblStyle')) if tpr is not None else None
    luoi = (kieu is not None and kieu.get(qn('w:val')) == 'TableGrid') or _has_borders(tpr)
    bo = tpr.find(qn('w:tblLayout')) if tpr is not None else None
    cot = [_number(g.get(qn('w:w'))) or 0 for g in tbl.iterfind(f'{qn("w:tblGrid")}/{qn("w:gridCol")}')]
    co_dinh = bo is not None and bo.get(qn('w:type')) == 'fixed' and sum(cot) > 0
    out = ['<table class="bang luoi">' if luoi else '<table class="bang">']
    if co_dinh:
        out.append('<colgroup>' + ''.join(f'<col style="width:{100 * w / sum(cot):.2f}%">' for w in cot) + '</colgroup>')
    hang, bo = _vertical_merges(tbl)
    for tr in tbl.iterfind(qn('w:tr')):
        out.append('<tr>')
        for tc in tr.iterfind(qn('w:tc')):
            if tc in bo:
                continue
            gs = tc.find(f'{qn("w:tcPr")}/{qn("w:gridSpan")}')
            span = int(_number(gs.get(qn('w:val'))) or 1) if gs is not None else 1
            noi = ''.join(''.join(h for h, _ in _paragraph_html(c, luoi, part)) if c.tag == _P else _table_html(c, part) for c in tc if c.tag in (_P, _TBL))
            thuoc = (f' colspan="{span}"' if span > 1 else '') + (f' rowspan="{hang[tc]}"' if hang.get(tc, 1) > 1 else '') + _cell_style(tc)
            out.append(f'<td{thuoc}>{noi}</td>')
        out.append('</tr>')
    return ''.join(out) + '</table>'


def _vmerge(tc):
    v = tc.find(f'{qn("w:tcPr")}/{qn("w:vMerge")}')
    return None if v is None else v.get(qn('w:val'), 'continue')


def _vertical_merges(tbl):
    """Gộp ô dọc (w:vMerge — tiêu đề bảng Mẫu số 15a): ({ô restart: số dòng gộp}, {ô continue — không vẽ}). Ba mẫu đơn không có."""
    if tbl.find(f'.//{qn("w:vMerge")}') is None:
        return {}, set()
    luoi = []                                   # mỗi dòng: [(ô, cột lưới đầu)]
    for tr in tbl.iterfind(qn('w:tr')):
        c, dong = 0, []
        for tc in tr.iterfind(qn('w:tc')):
            dong.append((tc, c))
            gs = tc.find(f'{qn("w:tcPr")}/{qn("w:gridSpan")}')
            c += int(_number(gs.get(qn('w:val'))) or 1) if gs is not None else 1
        luoi.append(dong)
    hang, bo = {}, set()
    for i, dong in enumerate(luoi):
        for tc, c in dong:
            if _vmerge(tc) != 'restart':
                continue
            n = 1
            for sau in luoi[i + 1:]:
                x = next((t for t, c2 in sau if c2 == c), None)
                if x is None or _vmerge(x) != 'continue':
                    break
                bo.add(x)
                n += 1
            hang[tc] = n
    return hang, bo


def _margins_mm(s):
    """Lề trang của mẫu (mm): {'top', 'right', 'bottom', 'left'}; thiếu → 20 mm."""
    return {k: round(getattr(s, f'{k}_margin').mm, 1) if getattr(s, f'{k}_margin') is not None else 20.0
            for k in ('top', 'right', 'bottom', 'left')}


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
# một khoảng xám dưới tờ cuối (người dùng: "fix UI phần thừa này"). In thì bỏ thu nhỏ (CSS @media print). tu_in: mở hộp in khi nạp xong.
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
# kéo ngang > 60 px lật trang như vuốt; trong trang không chọn chữ của tờ (user-select none). In / PDF / khung tự in (không frameElement hoặc tu_in):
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


@loi_rust_tep.chon_html()
def form_html(doc, tieu_de='Đơn đăng ký đất đai', tu_in=False, phong=None):
    """Trang HTML đầy đủ của đơn đã điền: mỗi trang giấy một tờ A4 (ngắt trang của mẫu — mẫu nhiều thửa: trang đơn + trang Danh sách
    các thửa đất), lề theo mẫu. Phần (section) sau của tài liệu (trang 15a khổ ngang) bắt đầu tờ mới: khổ ngang → tờ lớp
    "ngang", lề khác phần đầu → padding riêng của tờ. Mọi chữ đi qua html.escape (tên người gõ trên trang). tu_in=True: tự mở hộp in khi nạp xong. phong: phông
    chữ thay Cambria của đơn (Thông báo kết quả đăng ký dựng bằng Times New Roman — create_notice)."""
    trang, cua = [[]], [0]                      # cua: phần (section, thứ tự trong doc.sections) của từng tờ
    so = 0

    def to_moi():
        trang.append([])
        cua.append(so)
    for el in doc.element.body.iterchildren():
        if el.tag == _P:
            het = el.find(f'{qn("w:pPr")}/{qn("w:sectPr")}') is not None      # đoạn cuối một phần (trang 15a khổ ngang — create_form)
            if el.find(f'{qn("w:pPr")}/{qn("w:pageBreakBefore")}') is not None and trang[-1]:
                to_moi()
            if not het or ''.join(el.itertext()).strip() or el.find('.//' + qn('w:drawing')) is not None:
                phan = _paragraph_html(el, part=doc.part)
                for i, (h, co_chu) in enumerate(phan):
                    if i:
                        to_moi()
                    if i or co_chu or len(phan) == 1:     # phần trống trước chỗ ngắt trang: Word không vẽ dòng nào ở trang đó
                        trang[-1].append(h)
            if het:                                 # phần sau luôn sang trang (_end_section); đoạn trống mang ngắt phần không vẽ
                so += 1
                to_moi()
        elif el.tag == _TBL:
            trang[-1].append(_table_html(el, doc.part))
    le = _margins_mm(doc.sections[0])
    css = _CSS if not phong else _CSS.replace("font-family: Cambria, 'Times New Roman', serif", f"font-family: '{phong}', serif")
    css = (css.replace('TREN', f'{le["top"]:g}').replace('DUOI', f'{le["bottom"]:g}').replace('PHAI', f'{le["right"]:g}')
           .replace('TRAI', f'{le["left"]:g}'))
    cac_phan = list(doc.sections)

    def mo_to(k):
        """Thẻ mở của tờ thuộc phần k: phần đầu như cũ; phần khổ ngang → lớp ngang; lề khác phần đầu → padding riêng."""
        if not k or k >= len(cac_phan):
            return '<div class="to">'
        s = cac_phan[k]
        lop = ' ngang' if (s.page_width or 0) > (s.page_height or 0) else ''
        lk = _margins_mm(s)
        kieu = f' style="padding:{lk["top"]:g}mm {lk["right"]:g}mm {lk["bottom"]:g}mm {lk["left"]:g}mm"' if lk != le else ''
        return f'<div class="to{lop}"{kieu}>'
    to = ''.join(f'{mo_to(k)}<div class="noi">{"".join(x)}</div></div>' for x, k in zip(trang, cua) if x)
    js = _JS.replace('__IN__', _PRINT_JS if tu_in else '').replace('__TU_IN__', 'true' if tu_in else 'false')
    return (f'<!doctype html><html lang="vi"><head><meta charset="utf-8"><title>{html.escape(tieu_de)}</title>'
            f'<style>{css}</style></head><body><div id="khung"><div id="giay">{to}</div></div>'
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
    for f in BROWSER_PATHS:
        if Path(f).is_file():
            return f
    for ten in ('msedge', 'google-chrome', 'google-chrome-stable', 'chromium', 'chromium-browser', 'chrome'):
        w = shutil.which(ten)
        if w:
            return w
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


def _print_html(h):
    """HTML của form_html + thẻ meta PRINT_CSP ngay sau <head> (trước <style>/<script> mới có tác dụng). Không có <head> thì đặt
    thẻ lên đầu — trình duyệt vẫn nhận. Đã có CSP thì giữ nguyên, không chèn hai lần."""
    the = f'<meta http-equiv="Content-Security-Policy" content="{PRINT_CSP}">'
    if 'Content-Security-Policy' in h:
        return h
    if '<head>' in h:
        return h.replace('<head>', '<head>' + the, 1)
    return the + h


def _wait_for_file(f, het_han, nhip=0.25, on_dinh=2):
    """Chờ file f có và cỡ đứng yên on_dinh nhịp liền (trình duyệt ghi xong) trước het_han (time.monotonic) → True / False."""
    cu, lan = -1, 0
    while time.monotonic() < het_han:
        try:
            co = f.stat().st_size
        except OSError:
            co = -1
        if co > 0 and co == cu:
            lan += 1
            if lan >= on_dinh:
                return True
        else:
            lan = 0
        cu = co
        time.sleep(nhip)
    return False


def pdf_from_html(h, cho_giay=90):
    """HTML của form_html → bytes PDF khổ A4, đúng như bản in từ trình duyệt (CSS @media print). PdfError khi không làm được.
    msedge.exe trên Windows có thể thoát ngay (mã 0) rồi để tiến trình con ghi PDF sau đó ~1 s (đo 11/11/2026: thoát 0,0 s, file có
    sau 1 s) — nên chờ file xuất hiện và ghi xong thay vì kiểm ngay khi lệnh thoát."""
    exe = find_browser()
    if not exe:
        raise PdfError('Không thấy Microsoft Edge / Google Chrome trên máy để tạo PDF — bấm In đơn rồi chọn máy in "Lưu dưới dạng PDF"')
    with tempfile.TemporaryDirectory(prefix='gtdd_don_', ignore_cleanup_errors=True) as tm:   # tiến trình con của trình duyệt còn giữ file
        vao, ra = Path(tm) / 'don.html', Path(tm) / 'don.pdf'
        vao.write_text(_print_html(h), encoding='utf-8')
        # cờ tắt mạng nền / đồng bộ / cập nhật thành phần / ping liên kết (#1033): lượt in không cần mạng, cùng danh sách với
        # bản Rust (tuyen_ghi/pdf_in.rs)
        lenh = [exe, '--headless=new', '--disable-gpu', '--no-first-run', '--no-default-browser-check', '--disable-extensions',
                '--disable-background-networking', '--disable-sync', '--disable-component-update', '--no-pings',
                *LINUX_EXTRA_ARGS, f'--user-data-dir={Path(tm) / "ho_so_trinh_duyet"}', '--no-pdf-header-footer', f'--print-to-pdf={ra}',
                vao.as_uri()]
        try:
            subprocess.run(lenh, capture_output=True, timeout=cho_giay, stdin=subprocess.DEVNULL,
                           creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        except subprocess.TimeoutExpired:
            raise PdfError(f'Trình duyệt tạo PDF quá {cho_giay} giây — thử lại') from None
        except OSError as e:
            raise PdfError(f'Không chạy được trình duyệt để tạo PDF: {e}') from None
        if not _wait_for_file(ra, time.monotonic() + PDF_WRITE_WAIT_SECONDS):
            raise PdfError('Trình duyệt không tạo ra file PDF — thử lại, hoặc bấm In đơn rồi chọn "Lưu dưới dạng PDF"')
        return ra.read_bytes()


def split_pdf(pdf, so_trang_cuoi=1):
    """PDF đơn + CCCD → (bytes PDF các trang đơn, bytes PDF so_trang_cuoi trang cuối — trang CCCD). Không đủ trang → (pdf, None)."""
    from pypdf import PdfReader, PdfWriter
    rd = PdfReader(io.BytesIO(pdf))
    n = len(rd.pages)
    if n <= so_trang_cuoi:
        return pdf, None
    out = []
    for trang in (range(n - so_trang_cuoi), range(n - so_trang_cuoi, n)):
        w = PdfWriter()
        for i in trang:
            w.add_page(rd.pages[i])
        b = io.BytesIO()
        w.write(b)
        out.append(b.getvalue())
    return out[0], out[1]


def merge_duplex_pdf(cac_file):
    """14/11/2026 (nút In cả ngày, người dùng: "in 2 mặt"): ghép các file PDF theo thứ tự thành một PDF in hai mặt — file lẻ trang thì
    thêm một trang trắng cùng khổ trang cuối, file sau luôn bắt đầu ở mặt trước một tờ giấy mới. → bytes."""
    from pypdf import PdfReader, PdfWriter
    w = PdfWriter()
    for p in cac_file:
        rd = PdfReader(str(p))
        w.append(rd)
        if len(rd.pages) % 2:
            hop = rd.pages[-1].mediabox
            w.add_blank_page(width=float(hop.width), height=float(hop.height))
    b = io.BytesIO()
    w.write(b)
    return b.getvalue()


def sheet_conversion_hint(bang, dia_ban=''):
    """Câu hiện khi rê chuột vào dấu ? cạnh ô "Tờ bản đồ số" (11/11/2026, người dùng: ô ghi tờ cấp 2 nên cần cách quy đổi số tờ của địa
    bàn). bang = config.QUY_DOI_TO[địa bàn] (None → địa bàn chưa có bảng). Mỗi dòng một ý, dòng đầu nói rõ ô ghi tờ hiện hành."""
    dong = ['Ghi số tờ bản đồ địa chính hiện hành (sau sáp nhập, xã 2 cấp) — đúng tờ trong danh sách phân loại Bước 1.']
    if not bang:
        dong.append('Địa bàn chưa có bảng quy đổi tờ: tờ cũ giữ nguyên số.')
        return '\n'.join(dong)
    dong.append('Quy đổi từ tờ cũ:')

    def khoang(m):
        a, b, c = m['to_tu'], m['to_den'], m.get('cong', 0)
        tu, den = (f'{a}', f'{b}') if b < 9999 else (f'{a}', 'trở lên')
        if not c:
            return f'tờ {tu}–{den} giữ số' if b < 9999 else f'tờ {tu} {den} giữ số'
        return f'tờ {tu}–{den} cộng {c} (thành {a + c}–{b + c})'
    for m in bang.get('mac_dinh', []):
        dong.append(f'• {khoang(m)}')
    for m in bang.get('xa_cu', []):
        dong.append(f'• {m["ten"]} cũ: {khoang(m)}')
        if m.get('to_doi_thua'):
            dong.append(f'   (tờ {_number_ranges(m["to_doi_thua"])} đã đánh lại số thửa — kiểm số thửa trên bản đồ)')
    for thon, xa in (bang.get('thon_xa_cu') or {}).items():
        dong.append(f'• Thôn {thon} thuộc {xa} cũ.')
    return '\n'.join(dong)


def _number_ranges(ds):
    """[130, 131, 132, 138, 147] → '130–132, 138, 147'."""
    ds = sorted(set(int(x) for x in ds))
    ra, i = [], 0
    while i < len(ds):
        j = i
        while j + 1 < len(ds) and ds[j + 1] == ds[j] + 1:
            j += 1
        ra.append(f'{ds[i]}–{ds[j]}' if j > i + 1 else (f'{ds[i]}, {ds[j]}' if j == i + 1 else f'{ds[i]}'))
        i = j + 1
    return ', '.join(ra)


def dossier_code(mau, d, ma_xa):
    """Mã hồ sơ đơn ĐKĐĐ chưa có GCN: CHUACOGIAY_<mã xã>_<tờ>_<thửa> của thửa (mẫu nhiều thửa: thửa đầu bảng) — như ocr/don_dkdd.ma_ho_so.
    Thiếu mã xã / tờ / thửa → ''."""
    from ocr import don_dkdd
    if mau == 'nnN':
        ds = entered_parcels(d)
        to, thua = (_compact(ds[0].get('to')), _compact(ds[0].get('thua'))) if ds else ('', '')
    else:
        to, thua = _compact(d.get('to')), _compact(d.get('thua'))
    return don_dkdd.ma_ho_so(ma_xa, to, thua) if ma_xa and to and thua else ''


def save_dossier(don_pdf, gt_pdf, ma, thon, dd):
    """Ghi "<Mã> - GCN.pdf" (đơn đã ký) + "<Mã> - GT.pdf" (CCCD) vào dau_vao/bieu_mau_da_ky/<thôn>/<Mã>/ — thư mục Bước 4 chế độ OCR
    đơn ĐKĐĐ (--loai ddk, config.thu_muc_nguon_ddk) đọc; KHÔNG vào ho_so_quet/ (11/11/2026: ghi nhầm vào đó thì hồ sơ không vào phiên
    ddk_<thôn>, Bước 4 thường lại nhận là GCN). → đường dẫn tương đối với thư mục địa bàn. Trùng mã (thư mục đã có trong thôn, mã đã OCR)
    → ValueError lý do — may_chu/chuyen.kiem_trung(ddk=True). Dựng trọn trong thư mục tạm cạnh đích rồi đổi tên một lần: Bước 4 đang
    chạy không thấy hồ sơ dở."""
    from may_chu import chuyen
    from ocr import ingest
    ly_do = chuyen.kiem_trung(ma, thon, dd, ddk=True)
    if ly_do:
        raise ValueError(ly_do)
    ten = ingest.ten_thu_muc_ho_so(config.nfc(ma))
    dich = config.thu_muc_nguon_ddk(thon, dd['INPUT_BIEU_MAU_DA_KY']) / ten
    dich.parent.mkdir(parents=True, exist_ok=True)
    tam = dich.parent / f'.{ten}.dang_luu'
    shutil.rmtree(tam, ignore_errors=True)
    tam.mkdir()
    try:
        (tam / f'{ten} - GCN.pdf').write_bytes(don_pdf)
        if gt_pdf:
            (tam / f'{ten} - GT.pdf').write_bytes(gt_pdf)
        if dich.exists():
            raise ValueError(f'Thư mục "{ten}" vừa xuất hiện trong thôn {thon} — kiểm lại')
        tam.rename(dich)
    finally:
        shutil.rmtree(tam, ignore_errors=True)
    goc = dd.get('DIA_BAN_DIR')
    return str(dich.relative_to(goc)).replace('\\', '/') if goc else str(dich)


def save_id_card(gt_pdf, ma, thon, dd):
    """Bổ sung "<Mã> - GT.pdf" (CCCD) vào hồ sơ đã lưu thiếu GT trong dau_vao/bieu_mau_da_ky/<thôn>/<Mã>/ (11/11/2026: lưu không có thẻ
    rồi bổ sung sau). Ghi tạm rồi os.replace; thư mục chưa có / đã có GT → FileExistsError / FileNotFoundError. → đường dẫn tương đối."""
    import os
    from ocr import ingest
    ten = ingest.ten_thu_muc_ho_so(config.nfc(ma))
    dich = config.thu_muc_nguon_ddk(thon, dd['INPUT_BIEU_MAU_DA_KY']) / ten
    if not dich.is_dir():
        raise FileNotFoundError(f'Chưa có thư mục hồ sơ {ten} trong thôn {thon}')
    f = dich / f'{ten} - GT.pdf'
    if f.exists():
        raise FileExistsError(f'Hồ sơ {ten} đã có file CCCD')
    tam = dich / f'.{f.name}.part'
    tam.write_bytes(gt_pdf)
    os.replace(tam, f)
    goc = dd.get('DIA_BAN_DIR')
    return str(f.relative_to(goc)).replace('\\', '/') if goc else str(f)
