"""
Trang Nhập đơn đăng ký, phần thuần (không streamlit) — 10/11/2026, người dùng yêu cầu: nhập nhanh thông tin và in đơn luôn cho người
dân khỏi viết tay. Người vận hành gõ thông tin người kê khai và thửa đất; tao_don điền vào một trong ba mẫu Word có sẵn
(data/templates/word/ — cùng mẫu Bước 3; ô {{…}} thay bằng hàm của scripts/3_generate_forms.py), html_don dựng HTML từ chính file Word
đã điền để xem trước và in từ trình duyệt (khổ A4, lề theo mẫu; @page lề 0 nên trình duyệt không in đầu / chân trang, lề là padding
của tờ, lặp ở mỗi trang giấy nhờ box-decoration-break). Ô bỏ trống in thành dòng chấm để người dân viết tay (như Bước 3). Dòng "Kính gửi" của mẫu
ghi cứng "phường Việt Yên" → thay theo ô nhập (mặc định theo địa bàn — cùng hàm với Bước 3); ba dòng giấy tờ nộp kèm (1)–(3) thay theo ô
nhập. Không ghi gì vào dữ liệu địa bàn.
"""

import html
import io
import json
import re
from datetime import date
from pathlib import Path

from docx import Document
from docx.opc.exceptions import PackageNotFoundError
from docx.oxml.ns import qn

from core import paths  # noqa: F401  (đưa scripts/ vào sys.path)
from ocr import validate

config = paths.config

# mã mẫu → (nhãn trên trang, khóa đường dẫn mẫu Word trong config)
MAU = {'dat_o': ('Đất ở', 'WORD_DAT_O'), 'nn1': ('Nông nghiệp 1 thửa', 'WORD_NN_1_THUA'),
       'nnN': ('Nông nghiệp nhiều thửa', 'WORD_NN_NHIEU_THUA')}
CHO_DAI = '…' * 24              # ô bỏ trống → dòng chấm cho người dân viết tay (như Bước 3)
CHO_NGAN = '…' * 8              # ô ngắn: số thửa, tờ, diện tích, mã loại đất, thời điểm, thời hạn, địa danh
DONG_CHAM = '.' * 136           # dòng giấy tờ nộp kèm bỏ trống — như dòng (2), (3) của mẫu
THOI_HAN = ('Lâu dài', '50 năm')  # gợi ý ô Thời hạn đề nghị: đất ở lâu dài, đất nông nghiệp của cá nhân 50 năm (gõ được chữ khác)
NGUON_GOC = validate.NGUON_GOC_DANH_SACH      # gợi ý ô Nguồn gốc: danh sách chọn Nguồn gốc của báo cáo BIEU 01 (gõ được chữ khác)
MIME_DOCX = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
LOI_MAU = (ValueError, OSError, KeyError, PackageNotFoundError)    # tao_don: thiếu mẫu / mẫu hỏng (không phải .docx) / còn ô {{…}}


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
    """Ô Kính gửi điền sẵn — như Bước 3 (3_generate_forms.kinh_gui_mac_dinh): config.DIA_CHI_2_CAP có xã mới ('Xã Cẩm Lý') → 'Ủy ban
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
    """Ô Địa danh (dòng ký) điền sẵn — như Bước 3 (3_generate_forms.dia_danh_mac_dinh): tên có dấu của xã / phường đang làm."""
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
    cap = ((config.DIA_CHI_2_CAP.get(config.DIA_BAN) or {}).get('xa_moi') or '').split(' ')[0].lower()
    return {'xã': 'ONT', 'phường': 'ODT'}.get(cap)


def cac_thua(d):
    """Các dòng của bảng thửa (mẫu nhiều thửa) có ít nhất một ô có chữ."""
    return [t for t in (d.get('cac_thua') or []) if any(_gon(v) for v in t.values())]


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
    """Điền mẫu `mau` ('dat_o' / 'nn1' / 'nnN') bằng các ô nhập `d` → Document. d: kinh_gui, dia_danh, ngay (date), ho_ten, cccd,
    dia_chi, dien_thoai, email, giay_to (chữ dòng (1), (2), (3)); mẫu một thửa thêm thua, to, dia_chi_thua, dien_tich, loai_dat (mã,
    mã ghép 'ODT+CLN' hay chữ gõ tay), thoi_diem (chữ — năm — hoặc date → dd/mm/yyyy), thoi_han, nguon_goc; mẫu nhiều thửa thêm
    cac_thua [{thua, to, dia_chi, dien_tich, loai_dat, thoi_han, nguon_goc}].
    Họ tên in hoa như Bước 3; ô trống → dòng chấm (email trống để trống như Bước 3; ô bảng nhiều thửa để trống). Thiếu mẫu, hay mẫu
    còn ô {{…}} không có trong danh sách (mẫu bị sửa thêm ô) → ValueError."""
    b3 = _b3()
    tep = Path(getattr(config, MAU[mau][1]))
    if not tep.is_file():
        raise ValueError(f'Thiếu mẫu Word "{tep.name}" trong data/templates/word/')
    doc = Document(tep)
    ngay = d['ngay']
    dia_danh = _o(d.get('dia_danh'), CHO_NGAN)
    data = {'{{HO_TEN}}': _o(d.get('ho_ten')).upper(), '{{SO_CCCD}}': _o(d.get('cccd')), '{{DIA_CHI_CHU}}': _o(d.get('dia_chi')),
            '{{DIEN_THOAI}}': _o(d.get('dien_thoai')), '{{EMAIL}}': _gon(d.get('email')), '{{DIA_DANH}}': dia_danh,
            '{{NGAY}}': str(ngay.day), '{{THANG}}': str(ngay.month), '{{NAM}}': str(ngay.year)}
    ds = cac_thua(d) if mau == 'nnN' else []
    if mau == 'nnN':
        data['{{SO_LUONG_THUA}}'] = str(len(ds)) if ds else CHO_NGAN
    else:
        data.update({'{{SO_THUA}}': _o(d.get('thua'), CHO_NGAN), '{{SO_TO}}': _o(d.get('to'), CHO_NGAN),
                     '{{DIA_CHI_THUA}}': _o(d.get('dia_chi_thua')), '{{DIEN_TICH}}': _o(d.get('dien_tich'), CHO_NGAN),
                     '{{LOAI_DAT}}': _ma(d.get('loai_dat')) or CHO_NGAN,
                     '{{THOI_DIEM}}': _o(_thoi_diem(d.get('thoi_diem')), CHO_NGAN),
                     '{{THOI_HAN}}': _o(d.get('thoi_han'), CHO_NGAN), '{{NGUON_GOC}}': _o(d.get('nguon_goc'))})
    b3.dat_kinh_gui(doc, _o(d.get('kinh_gui')))
    _dat_giay_to(doc, list(d.get('giay_to') or []))
    b3.replace_placeholders(doc, data)
    if mau == 'nnN':
        b3.create_land_table(doc, [{'so_thua': _gon(t.get('thua')), 'so_to': _gon(t.get('to')), 'dia_chi': _gon(t.get('dia_chi')),
                                    'dien_tich': _gon(t.get('dien_tich')), 'loai_dat': _ma(t.get('loai_dat')),
                                    'thoi_han': _gon(t.get('thoi_han')), 'nguon_goc': _gon(t.get('nguon_goc'))} for t in ds],
                             ngay.day, ngay.month, ngay.year, dia_danh=dia_danh, mau_dia_chi=None)
    con = b3.remaining_placeholders(doc)
    if con:
        raise ValueError(f'Mẫu "{tep.name}" còn ô chưa điền được: {", ".join(sorted(con))}')
    return doc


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


def _manh_run(r):
    """Run → [(chữ, CSS)] và _SANG_TRANG ở chỗ ngắt trang."""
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


def _doan(p, trong_luoi=False):
    """Đoạn → [(HTML <p>, có chữ?)] tách tại ngắt trang (w:br type=page): phần đầu thuộc trang đang dựng, mỗi phần sau mở trang mới."""
    kieu = _kieu_doan(p, trong_luoi)
    phan, cur = [], []
    for r in p.iter(_R):
        for m in _manh_run(r):
            if m is _SANG_TRANG:
                phan.append(cur)
                cur = []
            else:
                cur.append(m)
    phan.append(cur)
    out = []
    for x in phan:
        noi = ''.join(f'<span style="{k}">{html.escape(t)}</span>' if k else html.escape(t) for t, k in x if t)
        out.append((f'<p style="{kieu}">{noi or "&nbsp;"}</p>', bool(''.join(t for t, _ in x).strip())))
    return out


def _co_vien(tpr):
    vien = tpr.find(qn('w:tblBorders')) if tpr is not None else None
    return vien is not None and any(v.get(qn('w:val')) not in (None, 'nil', 'none') for v in vien)


def _bang(tbl):
    """Bảng → <table>: kẻ ô khi kiểu Table Grid hoặc có viền; tblLayout fixed → độ rộng cột theo tblGrid (%), không thì trình duyệt tự
    co (như Word tự khớp); gộp ô ngang (gridSpan) → colspan."""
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
            noi = ''.join(''.join(h for h, _ in _doan(c, luoi)) if c.tag == _P else _bang(c) for c in tc if c.tag in (_P, _TBL))
            out.append(f'<td colspan="{span}">{noi}</td>' if span > 1 else f'<td>{noi}</td>')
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
p { margin: 0; white-space: pre-wrap; overflow-wrap: break-word; }
.bang { width: 100%; border-collapse: collapse; }
.bang td { padding: 0 5.4pt; vertical-align: top; }
.bang tr { break-inside: avoid; }
.luoi td { border: 0.5pt solid #000; }
@media print {
  html, body { background: #fff; padding: 0; }
  body { zoom: 1 !important; }
  .to { width: auto; min-height: 0; margin: 0; box-shadow: none; }
  .to + .to { break-before: page; }
}
"""
# Giãn dòng tối thiểu (CSS line-height theo cỡ chữ): bảng thửa giãn 1 dòng (Table Grid) mà để 1 thì dấu tiếng Việt hai dòng chạm nhau.
# Không nhân theo chiều cao dòng của phông như Word / LibreOffice (Cambria ≈ 1,17 cỡ chữ): LibreOffice dựng mẫu đất ở thành 2 trang,
# trang 2 chỉ còn khối ký — in từ trang này thì đơn một thửa vừa một trang A4, còn chỗ ký.
_DONG_TOI_THIEU = 1.2

# Xem trước: thu nhỏ tờ A4 vừa bề rộng khung (zoom); in thì zoom về 1 (CSS @media print). tu_in: mở hộp in khi khung nạp xong.
_JS = """(function () {
  var W = 210 * 96 / 25.4 + 24;
  function vua() { document.body.style.zoom = Math.min(1, document.documentElement.clientWidth / W); }
  vua(); window.addEventListener('resize', vua);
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
            phan = _doan(el)
            for i, (h, co_chu) in enumerate(phan):
                if i:
                    trang.append([])
                if i or co_chu or len(phan) == 1:     # phần trống trước chỗ ngắt trang: Word không vẽ dòng nào ở trang đó
                    trang[-1].append(h)
        elif el.tag == _TBL:
            trang[-1].append(_bang(el))
    le = _le_mm(doc.sections[0])
    css = (_CSS.replace('TREN', f'{le["top"]:g}').replace('DUOI', f'{le["bottom"]:g}').replace('PHAI', f'{le["right"]:g}')
           .replace('TRAI', f'{le["left"]:g}'))
    to = ''.join(f'<div class="to">{"".join(x)}</div>' for x in trang if x)
    js = _JS.replace('__IN__', _JS_IN if tu_in else '')
    return (f'<!doctype html><html lang="vi"><head><meta charset="utf-8"><title>{html.escape(tieu_de)}</title>'
            f'<style>{css}</style></head><body>{to}<script>{js}</script></body></html>')
