"""
Trang Nhập đơn đăng ký, phần thuần (máy chủ giao diện: ui/api/routers/nhap_don.py) — 10/11/2026, người dùng yêu cầu: nhập nhanh thông tin và in đơn luôn cho người
dân khỏi viết tay. Người vận hành gõ thông tin người kê khai và thửa đất; tao_don điền vào một trong ba mẫu Word có sẵn
(data/templates/word/ — cùng mẫu Bước 3; ô {{…}} thay bằng hàm của scripts/3_generate_forms.py), html_don dựng HTML từ chính file Word
đã điền để xem trước và in từ trình duyệt (khổ A4, lề theo mẫu; @page lề 0 nên trình duyệt không in đầu / chân trang, lề là padding
của tờ, lặp ở mỗi trang giấy nhờ box-decoration-break). Ô bỏ trống in thành dòng chấm để người dân viết tay (như Bước 3). Dòng "Kính gửi" của mẫu
ghi cứng "phường Việt Yên" → thay theo địa bàn đang chọn ở thanh bên (cùng hàm với Bước 3), địa danh dòng ký cũng theo địa bàn, ngày
làm đơn là hôm nay (trang không có ô cho ba thứ này); ba dòng giấy tờ nộp kèm (1)–(3) thay theo ô nhập.

CCCD + chữ ký từ điện thoại (10/11/2026, người dùng: "chụp CCCD 2 mặt … in cả đơn, cả 2 mặt cccd … gói lại thành 1 pdf gom đơn và cccd",
ký tay trên màn hình điện thoại; ảnh do máy chủ tiếp nhận nhận — scripts/may_chu/don.py, cccd.py):
  - tao_don(..., chu_ky=PNG): ảnh chữ ký + HỌ TÊN in hoa dưới dòng "(Ký, ghi rõ họ tên…)" của khối ký (mẫu nhiều thửa: cả khối ký cuối
    trang Danh sách các thửa đất); bỏ tối đa 3 dòng trống ở đầu đơn (trên mục 1) để khối ký thêm chỗ mà đơn một thửa vẫn vừa một trang.
  - tao_don(..., anh_cccd=(mặt trước, mặt sau)): thêm một trang cuối, hai mặt thẻ đúng cỡ thật 85,6 × 54 mm (như bản photo).
  - html_don vẽ cả ảnh trong file Word (chữ ký, mặt thẻ) để xem trước / in.
  - pdf_tu_html: in HTML ra PDF bằng Edge / Chrome không giao diện (giống hệt bản in từ trình duyệt; LibreOffice dựng mẫu đất ở thành 2
    trang); tach_pdf: trang đơn / trang CCCD. luu_ho_so: ghi "<Mã> - GCN.pdf" (đơn đã ký) + "<Mã> - GT.pdf" (CCCD) vào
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
import tempfile
import time
from datetime import date
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.shared import Mm
from docx.opc.exceptions import PackageNotFoundError
from docx.oxml.ns import qn

from core import paths  # noqa: F401  (đưa scripts/ vào sys.path)
from ocr import validate

config = paths.config

# mã mẫu → (nhãn trên trang, khóa đường dẫn mẫu Word trong config)
MAU = {'dat_o': ('Đất ở', 'WORD_DAT_O'), 'nn1': ('Nông nghiệp 1 thửa', 'WORD_NN_1_THUA'),
       'nnN': ('Nông nghiệp nhiều thửa', 'WORD_NN_NHIEU_THUA')}
CHO_DAI = '…' * 24              # ô bỏ trống → dòng chấm cho người dân viết tay (như Bước 3)
CHO_NGAN = '…' * 8              # ô ngắn: số thửa, tờ, thời hạn, địa danh, tổng số thửa
# Mỗi dòng có ô trống phải vừa MỘT dòng trên bản xem trước / bản in (người dùng 11/11/2026, dòng Điện thoại … Hộp thư: "thu gọn 1 line
# thôi" — hai ô CHO_DAI tràn sang dòng hai). Bản in dựng khổ A4: vùng chữ 210 mm − lề trái 30 − lề phải 20,1 = 453 pt (mẫu Word rộng
# 215,9 mm nên trong Word là 470 pt), cỡ 11. Máy không có Cambria (Mac) trình duyệt thay bằng Times New Roman: dấu … đậm rộng 11 pt
# (Cambria 8,5 pt) — đo bằng Times thì bốn dòng tràn khi để trống: b) số CCCD 460 pt, d) Điện thoại + Hộp thư, c) Diện tích (ô diện tích
# in hai lần) 463 pt, d) mục đích + thời điểm của mẫu đất ở 467 pt. Độ dài dưới đây đưa cả bốn về ≤ 441 pt
# (test_dong_co_o_trong_vua_mot_dong đo lại bằng phông thật).
CHO_CCCD = '…' * 20             # số CCCD (dòng có nhãn dài "Giấy tờ nhân thân/pháp nhân (3): CCCD")
CHO_DIEN_THOAI = '…' * 8
CHO_EMAIL = '…' * 9             # dài hơn ô điện thoại một chút: hộp thư viết tay cần chỗ hơn
CHO_HEP = '…' * 6               # diện tích (hai ô một dòng), mã loại đất, thời điểm sử dụng
DONG_CHAM = '.' * 136           # dòng giấy tờ nộp kèm bỏ trống — như dòng (2), (3) của mẫu
THOI_HAN = ('Lâu dài', '50 năm')  # gợi ý ô Thời hạn đề nghị: đất ở lâu dài, đất nông nghiệp của cá nhân 50 năm (gõ được chữ khác)
NGUON_GOC = validate.NGUON_GOC_DANH_SACH      # gợi ý ô Nguồn gốc: danh sách chọn Nguồn gốc của báo cáo BIEU 01 (gõ được chữ khác)
MIME_DOCX = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'


def _b3():
    """Module Bước 3 (tên bắt đầu bằng số): replace_placeholders, create_land_table, remaining_placeholders, safe_filename, Kính gửi /
    địa danh theo địa bàn (kinh_gui_mac_dinh, dia_danh_mac_dinh, dat_kinh_gui, thay_doan)."""
    return paths.load_script('3_generate_forms.py')


def nhan_mau(ma):
    return MAU[ma][0]


def _gon(v):
    """Ô nhập → chuỗi NFC gộp khoảng trắng; None / NaN (ô trống của bảng) → ''."""
    if v is None or (isinstance(v, float) and v != v):
        return ''
    return ' '.join(config.nfc(str(v)).split())


def _o(v, cho=CHO_DAI):
    return _gon(v) or cho


def _ma(v):
    """Mã loại đất gõ tay viết thường ('ont') → chữ hoa; mã ghép bỏ khoảng trắng quanh dấu + như GCN ('odt + cln' → 'ODT+CLN');
    chữ khác ('Đất ở + vườn') giữ nguyên."""
    s = _gon(v)
    phan = [p.strip() for p in s.split('+')]
    return '+'.join(phan).upper() if all(re.fullmatch(r'[A-Za-z]{2,4}', p) for p in phan) else s


def _thoi_diem(v):
    """Ô Sử dụng từ thời điểm: chữ (năm '1993', gõ tự do) giữ nguyên; ngày chọn trên lịch (date) → '15/10/1993'."""
    return v.strftime('%d/%m/%Y') if isinstance(v, date) else v


def kinh_gui_mac_dinh():
    """Chữ sau "Kính gửi:" của đơn — như Bước 3 (3_generate_forms.kinh_gui_mac_dinh): config.DIA_CHI_2_CAP có xã mới ('Xã Cẩm Lý') → 'Ủy ban
    nhân dân xã Cẩm Lý'; không có → chữ sẵn trong mẫu đất ở ('Ủy ban nhân dân phường Việt Yên'); mẫu không đọc được → ''."""
    noi_nhan = _b3().kinh_gui_mac_dinh()
    if noi_nhan:
        return noi_nhan
    try:
        for p in Document(config.WORD_DAT_O).paragraphs:
            if p.text.strip().startswith('Kính gửi'):
                return p.text.split(':', 1)[-1].strip()
    except Exception:  # noqa: BLE001 — mẫu thiếu / hỏng: tao_don báo lỗi rõ khi điền
        pass
    return ''


def dia_danh_mac_dinh():
    """Địa danh dòng ký của đơn — như Bước 3 (3_generate_forms.dia_danh_mac_dinh): tên có dấu của xã / phường đang làm."""
    return _b3().dia_danh_mac_dinh()


def loai_dat(mau):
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


def loai_dat_mac_dinh(mau):
    """Mã chọn sẵn ở ô Mục đích sử dụng: mẫu đất ở theo cấp của xã mới trong config.DIA_CHI_2_CAP (xã → ONT, phường → ODT); còn lại
    None (người nhập chọn)."""
    if mau != 'dat_o':
        return None
    cap = ((config.dia_chi_2_cap() or {}).get('xa_moi') or '').split(' ')[0].lower()
    return {'xã': 'ONT', 'phường': 'ODT'}.get(cap)


def cac_thua(d):
    """Các dòng của bảng thửa (mẫu nhiều thửa) đã nhập: có ít nhất một ô có chữ NGOÀI ô địa chỉ. Lưới của trang điền sẵn địa chỉ thôn
    đang chọn cho mọi dòng (11/11/2026, người dùng: "sao cột địa chỉ vẫn chưa tự fill vào vậy") nên dòng chỉ có địa chỉ là dòng chưa
    nhập — không vào đơn, không tính vào tổng số thửa."""
    return [t for t in (d.get('cac_thua') or []) if any(_gon(v) for k, v in t.items() if k != 'dia_chi')]


def _dat_giay_to(doc, giay_to):
    """Các dòng (1), (2), (3) ngay dưới "3. Những giấy tờ nộp kèm theo": ô có chữ → "(i) <chữ>", ô trống → "(i)" + dòng chấm."""
    thay_doan = _b3().thay_doan
    ps = doc.paragraphs
    i0 = next((i for i, p in enumerate(ps) if p.text.strip().startswith('3. Những giấy tờ')), None)
    if i0 is None:
        return
    for p in ps[i0 + 1:]:
        m = re.match(r'\s*\((\d)\)', p.text)
        if not m:
            break
        k = int(m.group(1))
        v = _gon(giay_to[k - 1]) if k <= len(giay_to) else ''
        thay_doan(p, f'({k}) {v}' if v else f'({k}){DONG_CHAM}')


def tao_don(mau, d):
    """Điền mẫu `mau` ('dat_o' / 'nn1' / 'nnN') bằng các ô nhập `d` → Document. d: ho_ten, cccd, dia_chi, dien_thoai, email, giay_to
    (chữ dòng (1), (2), (3)); kinh_gui, dia_danh, ngay (date) thiếu → theo địa bàn (kinh_gui_mac_dinh, dia_danh_mac_dinh) và hôm nay —
    trang không có ô cho ba thứ này, test truyền giá trị cố định; mẫu một thửa thêm thua, to, dia_chi_thua, dien_tich, loai_dat (mã,
    mã ghép 'ODT+CLN' hay chữ gõ tay), thoi_diem (chữ — năm — hoặc date → dd/mm/yyyy), thoi_han, nguon_goc; mẫu nhiều thửa thêm
    cac_thua [{thua, to, dia_chi, dien_tich, loai_dat, thoi_han, nguon_goc}].
    Họ tên in hoa như Bước 3; ô trống → dòng chấm (cả hộp thư điện tử — người dùng 10/11/2026: "phần hộp thư thiếu ....", Bước 3 để trống; ô bảng nhiều thửa để trống). Thiếu mẫu, hay mẫu
    còn ô {{…}} không có trong danh sách (mẫu bị sửa thêm ô) → ValueError."""
    b3 = _b3()
    tep = Path(getattr(config, MAU[mau][1]))
    if not tep.is_file():
        raise ValueError(f'Thiếu mẫu Word "{tep.name}" trong data/templates/word/')
    doc = Document(tep)
    ngay = d.get('ngay') or date.today()
    dia_danh = _o(d.get('dia_danh') or dia_danh_mac_dinh(), CHO_NGAN)
    data = {'{{HO_TEN}}': _o(d.get('ho_ten')).upper(), '{{SO_CCCD}}': _o(d.get('cccd'), CHO_CCCD), '{{DIA_CHI_CHU}}': _o(d.get('dia_chi')),
            '{{DIEN_THOAI}}': _o(d.get('dien_thoai'), CHO_DIEN_THOAI), '{{EMAIL}}': _o(d.get('email'), CHO_EMAIL), '{{DIA_DANH}}': dia_danh,
            '{{NGAY}}': b3.so_ngay(ngay.day), '{{THANG}}': b3.so_thang(ngay.month), '{{NAM}}': str(ngay.year)}
    ds = cac_thua(d) if mau == 'nnN' else []
    if mau == 'nnN':
        data['{{SO_LUONG_THUA}}'] = str(len(ds)) if ds else CHO_NGAN
    else:
        data.update({'{{SO_THUA}}': _o(d.get('thua'), CHO_NGAN), '{{SO_TO}}': _o(d.get('to'), CHO_NGAN),
                     '{{DIA_CHI_THUA}}': _o(d.get('dia_chi_thua')), '{{DIEN_TICH}}': _o(d.get('dien_tich'), CHO_HEP),
                     '{{LOAI_DAT}}': _ma(d.get('loai_dat')) or CHO_HEP,
                     '{{THOI_DIEM}}': _o(_thoi_diem(d.get('thoi_diem')), CHO_HEP),
                     '{{THOI_HAN}}': _o(d.get('thoi_han'), CHO_NGAN), '{{NGUON_GOC}}': _o(d.get('nguon_goc'))})
    if d.get('chu_ky'):
        _bot_dong_trong(doc)
    b3.dat_kinh_gui(doc, _o(d.get('kinh_gui') or kinh_gui_mac_dinh()))
    _dat_giay_to(doc, list(d.get('giay_to') or []))
    b3.replace_placeholders(doc, data)
    b3.chuan_dong_ngay(doc)                # dòng địa danh, ngày tháng năm của khối ký: nghiêng cả dòng, không đậm (thể thức văn bản hành chính)
    if mau == 'nnN':
        b3.create_land_table(doc, [{'so_thua': _gon(t.get('thua')), 'so_to': _gon(t.get('to')), 'dia_chi': _gon(t.get('dia_chi')),
                                    'dien_tich': _gon(t.get('dien_tich')), 'loai_dat': _ma(t.get('loai_dat')),
                                    'thoi_han': _gon(t.get('thoi_han')), 'nguon_goc': _gon(t.get('nguon_goc'))} for t in ds],
                             ngay.day, ngay.month, ngay.year, dia_danh=dia_danh, mau_dia_chi=None)
    con = b3.remaining_placeholders(doc)
    if con:
        raise ValueError(f'Mẫu "{tep.name}" còn ô chưa điền được: {", ".join(sorted(con))}')
    if d.get('chu_ky'):
        _dat_chu_ky(doc, d['chu_ky'], _gon(d.get('ho_ten')).upper())
    cccd = [a for a in (d.get('anh_cccd') or ()) if a]
    if cccd:
        _them_trang_cccd(doc, cccd)
    return doc


CHU_KY_CAO_MM = 15          # chiều cao ảnh chữ ký trên đơn
THE_RONG_MM = 85.6          # CCCD in đúng cỡ thật


def _bot_dong_trong(doc, toi_da=3):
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


def _them_chu_ky(o, png, ten, thut=None):
    """Ảnh chữ ký rồi họ tên, canh giữa; thut: thụt trái của khối ký trong ô (khối ký cuối bảng thửa nằm nửa phải trang)."""
    p = o.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.left_indent = thut
    p.paragraph_format.space_before = Mm(1)
    p.paragraph_format.space_after = Mm(0)
    p.add_run().add_picture(io.BytesIO(png), height=Mm(CHU_KY_CAO_MM))
    if ten:
        q = o.add_paragraph()
        q.alignment = WD_ALIGN_PARAGRAPH.CENTER
        q.paragraph_format.left_indent = thut
        q.paragraph_format.space_after = Mm(0)
        q.add_run(ten).bold = True


def _dat_chu_ky(doc, png, ten):
    """Ảnh chữ ký + họ tên in hoa dưới khối "Người kê khai … (Ký[,| và] ghi rõ họ tên…)" (ô phải của bảng ký cuối trang đơn); mẫu nhiều thửa
    thêm ở khối ký cuối bảng Danh sách các thửa đất — canh giữa, cùng thụt trái với khối đó (3_generate_forms.KHOI_KY_THUT_MM) nên chữ
    ký nằm ngay dưới, thẳng tâm với "Người kê khai"."""
    for t in doc.tables:
        for o in (c for r in t.rows for c in r.cells):
            if 'ghi rõ họ tên' in o.text and not any(x.tag == qn('w:drawing') for x in o._tc.iter()):
                _them_chu_ky(o, png, ten, o.paragraphs[0].paragraph_format.left_indent)
                break


def _them_trang_cccd(doc, anh):
    """Trang cuối: các mặt thẻ (bytes JPEG) đúng cỡ thật, giữa trang, cách nhau 12 mm."""
    p = doc.add_paragraph()
    p.add_run().add_break(WD_BREAK.PAGE)
    for i, a in enumerate(anh):
        q = doc.add_paragraph()
        q.alignment = WD_ALIGN_PARAGRAPH.CENTER
        q.paragraph_format.space_before = Mm(12 if i else 6)
        q.paragraph_format.space_after = Mm(0)
        q.add_run().add_picture(io.BytesIO(a), width=Mm(THE_RONG_MM))


def ten_file(mau, d):
    """Tên file Word tải về, như Bước 3: Don_<tên>_To<tờ>_Thua<thửa>.docx (một thửa) / Don_<tên>_<n>_thua.docx (nhiều thửa)."""
    sf = _b3().safe_filename
    ten = sf(_gon(d.get('ho_ten'))) or 'dang_ky'
    if mau == 'nnN':
        return f'Don_{ten}_{len(cac_thua(d))}_thua.docx'
    to, thua = sf(_gon(d.get('to'))), sf(_gon(d.get('thua')))
    return f'Don_{ten}_To{to}_Thua{thua}.docx' if to and thua else f'Don_{ten}.docx'


def docx_bytes(doc):
    b = io.BytesIO()
    doc.save(b)
    return b.getvalue()


# ---------------------------------------------------------------------------------------------------------------------------------
# Dựng HTML từ file Word đã điền (chỉ phần ba mẫu dùng: đoạn — canh lề, khoảng cách, thụt, run đậm / nghiêng / gạch chân / cỡ chữ, xuống
# dòng, ngắt trang; bảng — kẻ ô Table Grid, gộp ô ngang, độ rộng cột cố định). Chữ luôn đen (Bước 3 tô đỏ địa chỉ trong bảng).
# ---------------------------------------------------------------------------------------------------------------------------------
_P, _TBL, _R = qn('w:p'), qn('w:tbl'), qn('w:r')
_SANG_TRANG = object()
_CANH = {'center': 'center', 'right': 'right', 'end': 'right', 'both': 'justify', 'distribute': 'justify'}


def _so(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _pt(v, mac_dinh=0.0):
    """Twips (1/20 pt) của thuộc tính XML → pt."""
    x = _so(v)
    return mac_dinh if x is None else x / 20


def _bat(rpr, the):
    x = rpr.find(qn(the)) if rpr is not None else None
    return x is not None and x.get(qn('w:val'), 'true') not in ('0', 'false', 'off', 'none')


class _Raw(str):
    """Mảnh HTML dựng sẵn (ảnh) — _doan không thoát chữ."""


def _anh_run(dr, part):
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
    if ext is not None and _so(ext.get('cx')) and _so(ext.get('cy')):
        co = f'width:{_so(ext.get("cx")) / 36000:.2f}mm;height:{_so(ext.get("cy")) / 36000:.2f}mm;'
    return _Raw(f'<img src="{src}" alt="" style="{co}vertical-align:bottom">')


def _manh_run(r, part=None):
    """Run → [(chữ, CSS)] và _SANG_TRANG ở chỗ ngắt trang; ảnh (w:drawing) → (_Raw <img>, '')."""
    rpr = r.find(qn('w:rPr'))
    kieu = ''.join(css for bat, css in ((_bat(rpr, 'w:b'), 'font-weight:700;'), (_bat(rpr, 'w:i'), 'font-style:italic;'),
                                        (_bat(rpr, 'w:u'), 'text-decoration:underline;')) if bat)
    sz = _so(rpr.find(qn('w:sz')).get(qn('w:val'))) if rpr is not None and rpr.find(qn('w:sz')) is not None else None
    if sz:
        kieu += f'font-size:{sz / 2:g}pt;'
    out = []
    for c in r:
        if c.tag == qn('w:t'):
            out.append((c.text or '', kieu))
        elif c.tag in (qn('w:br'), qn('w:cr')):
            out.append(_SANG_TRANG if c.get(qn('w:type')) == 'page' else ('\n', kieu))
        elif c.tag == qn('w:tab'):
            out.append(('\t', kieu))
        elif c.tag == qn('w:noBreakHyphen'):
            out.append(('-', kieu))
        elif c.tag == qn('w:drawing'):
            img = _anh_run(c, part)
            if img:
                out.append((img, ''))
    return out


def _kieu_doan(p, trong_luoi):
    """CSS của đoạn: canh lề, khoảng cách trước / sau, giãn dòng (mặc định kiểu Normal của mẫu: sau 10 pt, 1,15 dòng; trong bảng kẻ ô:
    0 pt, 1 dòng — như Table Grid), thụt lề."""
    ppr = p.find(qn('w:pPr'))

    def the(t):
        return ppr.find(qn(t)) if ppr is not None else None

    jc, sp, ind = the('w:jc'), the('w:spacing'), the('w:ind')
    canh = _CANH.get(jc.get(qn('w:val')) if jc is not None else '', 'left')
    truoc, sau, dong = 0.0, (0.0 if trong_luoi else 10.0), (1.0 if trong_luoi else 1.15)
    if sp is not None:
        truoc, sau = _pt(sp.get(qn('w:before')), truoc), _pt(sp.get(qn('w:after')), sau)
        if _so(sp.get(qn('w:line'))) and sp.get(qn('w:lineRule'), 'auto') == 'auto':
            dong = _so(sp.get(qn('w:line'))) / 240
    trai = thut = 0.0
    if ind is not None:
        trai = _pt(ind.get(qn('w:left')) or ind.get(qn('w:start')))
        thut = _pt(ind.get(qn('w:firstLine'))) - _pt(ind.get(qn('w:hanging')))
    return (f'text-align:{canh};margin:{truoc:g}pt 0 {sau:g}pt {trai:g}pt;line-height:{max(dong, _DONG_TOI_THIEU):.3g};'
            f'text-indent:{thut:g}pt')


def _doan(p, trong_luoi=False, part=None):
    """Đoạn → [(HTML <p>, có chữ?)] tách tại ngắt trang (w:br type=page): phần đầu thuộc trang đang dựng, mỗi phần sau mở trang mới."""
    kieu = _kieu_doan(p, trong_luoi)
    phan, cur = [], []
    for r in p.iter(_R):
        for m in _manh_run(r, part):
            if m is _SANG_TRANG:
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


def _co_vien(tpr):
    vien = tpr.find(qn('w:tblBorders')) if tpr is not None else None
    return vien is not None and any(v.get(qn('w:val')) not in (None, 'nil', 'none') for v in vien)


_CANH_VIEN = {'top': 'top', 'left': 'left', 'start': 'left', 'bottom': 'bottom', 'right': 'right', 'end': 'right'}


def _kieu_o(tc):
    """Thuộc tính style của <td> theo w:tcPr của ô: cạnh bị tắt viền trong Word (w:tcBorders … val nil / none) → bỏ viền cạnh đó (khối ký
    cuối bảng Danh sách các thửa đất không kẻ khung — 3_generate_forms.bo_vien_o); w:vAlign center / bottom → chữ giữa / đáy ô theo
    chiều dọc (tiêu đề bảng thửa; mặc định của bản in là sát đỉnh ô). Không có gì → ''."""
    tcpr = tc.find(qn('w:tcPr'))
    if tcpr is None:
        return ''
    vien, doc = tcpr.find(qn('w:tcBorders')), tcpr.find(qn('w:vAlign'))
    bo = sorted({_CANH_VIEN[c.tag.split('}')[1]] for c in (vien if vien is not None else ())
                 if c.tag.split('}')[1] in _CANH_VIEN and c.get(qn('w:val')) in ('nil', 'none')})
    kieu = ''.join(f'border-{c}:none;' for c in bo)
    kieu += {'center': 'vertical-align:middle;', 'bottom': 'vertical-align:bottom;'}.get(doc.get(qn('w:val')) if doc is not None else '', '')
    return f' style="{kieu}"' if kieu else ''


def _bang(tbl, part=None):
    """Bảng → <table>: kẻ ô khi kiểu Table Grid hoặc có viền; tblLayout fixed → độ rộng cột theo tblGrid (%), không thì trình duyệt tự
    co (như Word tự khớp); gộp ô ngang (gridSpan) → colspan; viền riêng / canh dọc của ô (tcBorders nil, vAlign) → style của <td> (_kieu_o)."""
    tpr = tbl.find(qn('w:tblPr'))
    kieu = tpr.find(qn('w:tblStyle')) if tpr is not None else None
    luoi = (kieu is not None and kieu.get(qn('w:val')) == 'TableGrid') or _co_vien(tpr)
    bo = tpr.find(qn('w:tblLayout')) if tpr is not None else None
    cot = [_so(g.get(qn('w:w'))) or 0 for g in tbl.iterfind(f'{qn("w:tblGrid")}/{qn("w:gridCol")}')]
    co_dinh = bo is not None and bo.get(qn('w:type')) == 'fixed' and sum(cot) > 0
    out = ['<table class="bang luoi">' if luoi else '<table class="bang">']
    if co_dinh:
        out.append('<colgroup>' + ''.join(f'<col style="width:{100 * w / sum(cot):.2f}%">' for w in cot) + '</colgroup>')
    for tr in tbl.iterfind(qn('w:tr')):
        out.append('<tr>')
        for tc in tr.iterfind(qn('w:tc')):
            gs = tc.find(f'{qn("w:tcPr")}/{qn("w:gridSpan")}')
            span = int(_so(gs.get(qn('w:val'))) or 1) if gs is not None else 1
            noi = ''.join(''.join(h for h, _ in _doan(c, luoi, part)) if c.tag == _P else _bang(c, part) for c in tc if c.tag in (_P, _TBL))
            thuoc = (f' colspan="{span}"' if span > 1 else '') + _kieu_o(tc)
            out.append(f'<td{thuoc}>{noi}</td>')
        out.append('</tr>')
    return ''.join(out) + '</table>'


def _le_mm(s):
    """Lề trang của mẫu (mm): {'top', 'right', 'bottom', 'left'}; thiếu → 20 mm."""
    return {k: round(getattr(s, f'{k}_margin').mm, 1) if getattr(s, f'{k}_margin') is not None else 20.0
            for k in ('top', 'right', 'bottom', 'left')}


# Lề giấy là padding của tờ, box-decoration-break: clone để trang giấy nào của tờ (bảng thửa dài sang trang) cũng có lề trên / dưới;
# @page lề 0 nên trình duyệt không còn chỗ in đầu / chân trang (ngày, địa chỉ trang).
_CSS = """
@page { size: A4; margin: 0; }
html { background: #ececec; }
body { margin: 0; padding: 12px 0; font-family: Cambria, 'Times New Roman', serif; font-size: 11pt; color: #000; }
.to { box-sizing: border-box; width: 210mm; min-height: 297mm; margin: 0 auto 12px; padding: TRENmm PHAImm DUOImm TRAImm;
      background: #fff; box-shadow: 0 1px 3px rgba(0, 0, 0, .18); -webkit-box-decoration-break: clone; box-decoration-break: clone; }
.to:last-child { margin-bottom: 0; }
.to:not(.an) { margin-bottom: 0; }
.to.an { display: none; }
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
  #giay { width: auto; margin: 0 !important; transform: none !important; }
  .to { width: auto; min-height: 0; margin: 0; box-shadow: none; }
  .to + .to { break-before: page; }
  .to.an { display: block !important; }
  #lat { display: none !important; }
}
"""
# Giãn dòng tối thiểu (CSS line-height theo cỡ chữ): bảng thửa giãn 1 dòng (Table Grid) mà để 1 thì dấu tiếng Việt hai dòng chạm nhau.
# Không nhân theo chiều cao dòng của phông như Word / LibreOffice (Cambria ≈ 1,17 cỡ chữ): LibreOffice dựng mẫu đất ở thành 2 trang,
# trang 2 chỉ còn khối ký — in từ trang này thì đơn một thửa vừa một trang A4, còn chỗ ký.
_DONG_TOI_THIEU = 1.2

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
# sự kiện nên chụm hai ngón phóng quá nhanh — người dùng 10/11/2026), vẽ lại theo requestAnimationFrame,
# hoặc nút − / % / + của trang (nhap_don/bo-cuc.ts — gọi window.ndZoom; lăn chuột báo lại trang qua parent.__ndZoomNhan).
# Tờ rộng / cao hơn khung: #khung rộng / cao theo tờ, khung cuộn bên trong (kéo chuột để di).
_JS = """(function () {
  var A4 = 210 * 96 / 25.4, A4C = 297 * 96 / 25.4, LAT = 44, k = document.getElementById('khung'), g = document.getElementById('giay'),
      to = [].slice.call(document.querySelectorAll('.to')), z = 1, i = 0, fe = null;
  try { fe = __TU_IN__ ? null : window.frameElement; } catch (e) {}
  try { z = parseFloat(localStorage.getItem('gtdd_nd_zoom')) || 1; } catch (e) {}
  try { i = parseInt(sessionStorage.getItem('gtdd_nd_trang'), 10) || 0; } catch (e) {}
  function vuaTrang() {
    [].forEach.call(document.querySelectorAll('.to > .noi'), function (n) {
      var cs = getComputedStyle(n.parentNode), co = A4C - parseFloat(cs.paddingTop) - parseFloat(cs.paddingBottom) - 2;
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
    var H = caoKhung();
    var w = document.documentElement.clientWidth, h = H || window.innerHeight,
        rong = (w - 24) / A4, cao = (h - 24 - (fe && to.length > 1 ? LAT : 0)) / A4C,
        s = (H ? Math.min(rong, cao) : Math.min(1, rong)) * z;
    g.style.transform = 'scale(' + s + ')';
    g.style.marginLeft = Math.max(12, (w - A4 * s) / 2) + 'px';
    k.style.width = A4 * s + 24 > w ? Math.ceil(A4 * s + 24) + 'px' : '';
    k.style.height = Math.ceil(g.offsetHeight * s) + 'px';
  }
  window.ndTrang = function (d) { var cu = i; i += d; trang(); if (i !== cu) { vua(); window.scrollTo(0, 0); } };
  window.ndZoom = function (v) { z = v; vua(); };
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
      try { if (parent.__ndZoomNhan) parent.__ndZoomNhan(z); } catch (e3) {}
    });
  }, { passive: false });
  if (fe) document.documentElement.classList.add('trong-trang');
  vuaTrang(); trang(); vua(); window.addEventListener('resize', vua);
  __IN__
})();"""
_JS_IN = "window.addEventListener('load', function () { setTimeout(function () { window.focus(); window.print(); }, 150); });"


def html_don(doc, tieu_de='Đơn đăng ký đất đai', tu_in=False):
    """Trang HTML đầy đủ của đơn đã điền: mỗi trang giấy một tờ A4 (ngắt trang của mẫu — mẫu nhiều thửa: trang đơn + trang Danh sách
    các thửa đất), lề theo mẫu. Mọi chữ đi qua html.escape (tên người gõ trên trang). tu_in=True: tự mở hộp in khi nạp xong."""
    trang = [[]]
    for el in doc.element.body.iterchildren():
        if el.tag == _P:
            if el.find(f'{qn("w:pPr")}/{qn("w:pageBreakBefore")}') is not None and trang[-1]:
                trang.append([])
            phan = _doan(el, part=doc.part)
            for i, (h, co_chu) in enumerate(phan):
                if i:
                    trang.append([])
                if i or co_chu or len(phan) == 1:     # phần trống trước chỗ ngắt trang: Word không vẽ dòng nào ở trang đó
                    trang[-1].append(h)
        elif el.tag == _TBL:
            trang[-1].append(_bang(el, doc.part))
    le = _le_mm(doc.sections[0])
    css = (_CSS.replace('TREN', f'{le["top"]:g}').replace('DUOI', f'{le["bottom"]:g}').replace('PHAI', f'{le["right"]:g}')
           .replace('TRAI', f'{le["left"]:g}'))
    to = ''.join(f'<div class="to"><div class="noi">{"".join(x)}</div></div>' for x in trang if x)
    js = _JS.replace('__IN__', _JS_IN if tu_in else '').replace('__TU_IN__', 'true' if tu_in else 'false')
    return (f'<!doctype html><html lang="vi"><head><meta charset="utf-8"><title>{html.escape(tieu_de)}</title>'
            f'<style>{css}</style></head><body><div id="khung"><div id="giay">{to}</div></div>'
            '<div id="lat" hidden><button type="button" id="lat-truoc" aria-label="Trang trước" title="Trang trước (←)">‹</button>'
            '<span id="lat-so"></span><button type="button" id="lat-sau" aria-label="Trang sau" title="Trang sau (→)">›</button></div>'
            f'<script>{js}</script></body></html>')


# ---------------------------------------------------------------------------------------------------------------------------------
# PDF (in HTML bằng trình duyệt không giao diện) và lưu vào hồ sơ quét
# ---------------------------------------------------------------------------------------------------------------------------------
TRINH_DUYET = [
    r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',      # Windows 10/11 luôn có Edge
    r'C:\Program Files\Microsoft\Edge\Application\msedge.exe',
    r'C:\Program Files\Google\Chrome\Application\chrome.exe',
    r'C:\Program Files (x86)\Google\Chrome\Application\chrome.exe',
    '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
    '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
    '/Applications/Chromium.app/Contents/MacOS/Chromium',
]


class LoiPdf(RuntimeError):
    """Không tạo được PDF (không có trình duyệt, trình duyệt lỗi / quá giờ)."""


def tim_trinh_duyet():
    for f in TRINH_DUYET:
        if Path(f).is_file():
            return f
    for ten in ('msedge', 'google-chrome', 'google-chrome-stable', 'chromium', 'chromium-browser', 'chrome'):
        w = shutil.which(ten)
        if w:
            return w
    return None


CHO_GHI_PDF_GIAY = 15                # sau khi lệnh trình duyệt thoát, chờ tối đa bấy nhiêu giây để file PDF ghi xong


def _cho_file_xong(f, het_han, nhip=0.25, on_dinh=2):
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


def pdf_tu_html(h, cho_giay=90):
    """HTML của html_don → bytes PDF khổ A4, đúng như bản in từ trình duyệt (CSS @media print). LoiPdf khi không làm được.
    msedge.exe trên Windows có thể thoát ngay (mã 0) rồi để tiến trình con ghi PDF sau đó ~1 s (đo 11/11/2026: thoát 0,0 s, file có
    sau 1 s) — nên chờ file xuất hiện và ghi xong thay vì kiểm ngay khi lệnh thoát."""
    exe = tim_trinh_duyet()
    if not exe:
        raise LoiPdf('Không thấy Microsoft Edge / Google Chrome trên máy để tạo PDF — bấm In đơn rồi chọn máy in "Lưu dưới dạng PDF"')
    with tempfile.TemporaryDirectory(prefix='gtdd_don_', ignore_cleanup_errors=True) as tm:   # tiến trình con của trình duyệt còn giữ file
        vao, ra = Path(tm) / 'don.html', Path(tm) / 'don.pdf'
        vao.write_text(h, encoding='utf-8')
        lenh = [exe, '--headless=new', '--disable-gpu', '--no-first-run', '--no-default-browser-check', '--disable-extensions',
                f'--user-data-dir={Path(tm) / "ho_so_trinh_duyet"}', '--no-pdf-header-footer', f'--print-to-pdf={ra}', vao.as_uri()]
        try:
            subprocess.run(lenh, capture_output=True, timeout=cho_giay, stdin=subprocess.DEVNULL,
                           creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        except subprocess.TimeoutExpired:
            raise LoiPdf(f'Trình duyệt tạo PDF quá {cho_giay} giây — thử lại') from None
        except OSError as e:
            raise LoiPdf(f'Không chạy được trình duyệt để tạo PDF: {e}') from None
        if not _cho_file_xong(ra, time.monotonic() + CHO_GHI_PDF_GIAY):
            raise LoiPdf('Trình duyệt không tạo ra file PDF — thử lại, hoặc bấm In đơn rồi chọn "Lưu dưới dạng PDF"')
        return ra.read_bytes()


def tach_pdf(pdf, so_trang_cuoi=1):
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


def ghep_in_hai_mat(cac_file):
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


def goi_y_quy_doi_to(bang, dia_ban=''):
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
            dong.append(f'   (tờ {_day_so(m["to_doi_thua"])} đã đánh lại số thửa — kiểm số thửa trên bản đồ)')
    for thon, xa in (bang.get('thon_xa_cu') or {}).items():
        dong.append(f'• Thôn {thon} thuộc {xa} cũ.')
    return '\n'.join(dong)


def _day_so(ds):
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


def ma_ho_so(mau, d, ma_xa):
    """Mã hồ sơ đơn ĐKĐĐ chưa có GCN: CHUACOGIAY_<mã xã>_<tờ>_<thửa> của thửa (mẫu nhiều thửa: thửa đầu bảng) — như ocr/don_dkdd.ma_ho_so.
    Thiếu mã xã / tờ / thửa → ''."""
    from ocr import don_dkdd
    if mau == 'nnN':
        ds = cac_thua(d)
        to, thua = (_gon(ds[0].get('to')), _gon(ds[0].get('thua'))) if ds else ('', '')
    else:
        to, thua = _gon(d.get('to')), _gon(d.get('thua'))
    return don_dkdd.ma_ho_so(ma_xa, to, thua) if ma_xa and to and thua else ''


def luu_ho_so(don_pdf, gt_pdf, ma, thon, dd):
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


def luu_gt(gt_pdf, ma, thon, dd):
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
