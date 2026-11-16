"""
Bước 3: Tạo đơn đăng ký (Word) cho hồ sơ đã xác minh chủ và xác minh CHƯA cấp GCN.

Đọc bảng theo dõi Bước 2 (THEO_DOI_GCN.xlsx). Chỉ tạo mẫu khi:
- Xác minh chủ = Đã xác minh, Tình trạng cấp GCN = Chưa cấp;
- đủ dữ liệu: chủ sử dụng xác minh, số tờ, số thửa, diện tích, địa chỉ thửa, mã loại đất.
Mọi trường hợp khác được ghi lý do vào dot/<mã phiên>/bieu_mau/LY_DO_CHUA_TAO_<mã phiên>.xlsx.
Đơn đã có trong dat_o/, nong_nghiep_*/ mà lần chạy này không tạo lại (thửa không còn đủ điều kiện, đổi tên chủ, tạo lỗi) được dời
sang bieu_mau/_cu_<giờ chạy>/<thư mục>/ — không xóa: thư mục đơn chỉ còn đơn đúng với sổ theo dõi hiện tại. Đơn cùng tên đang có mà
chữ khác bản vừa sinh (sửa tay trong Word; chỉ khác ngày lập thì không tính) cũng được dời vào đó trước khi ghi đơn mới.
Đất nông nghiệp: các thửa cùng tên chủ xác minh trong cùng xã cũ (cột Xã 3 cấp — sổ không còn cột TDP từ 06/11/2026) gộp một đơn
nhiều thửa. Hai đơn trùng tên file (cùng tên chủ ở hai xã cũ) thì đơn sau thêm hậu tố _<Xã 3 cấp>.

Đơn để trống phần người (người dùng chốt 06/11/2026 — sổ không còn cột Số CCCD, Địa chỉ thường trú, Số điện thoại, Thời điểm bắt đầu
sử dụng, Nguồn gốc sử dụng, Thời hạn đề nghị): CCCD, địa chỉ, điện thoại để dòng chấm cho người dân viết tay; thời điểm, nguồn gốc,
thời hạn để trống. Thông tin người đọc từ thẻ CCCD quét kèm đơn đã ký (Bước 4 --loai ddk).

Ba mẫu Word theo mẫu đơn Phụ lục 01 (16/11/2026, người dùng gửi "Phụ lục 01 … Mẫu đơn ĐK và Xác nhận"): họ tên kèm "năm sinh:
{{NAM_SINH}}" (sổ không có → dòng chấm viết tay); "c) Diện tích (6): X m²: sử dụng chung: {{DT_CHUNG}} m²; sử dụng riêng: {{DT_RIENG}}
m²" (chung để chấm, riêng = diện tích thửa); "Diện tích quản lý: {{DT_QUAN_LY}}" để chấm (chỉ người quản lý đất ghi); mục "đ) Thời hạn
đề nghị"; diện tích làm tròn một chữ số thập phân (dien_tich_in: "300" → "300,0").

Dòng "Kính gửi" và địa danh dòng ký theo địa bàn (10/11/2026 — ba mẫu làm hồi Việt Yên ghi cứng "Ủy ban nhân dân phường Việt Yên", địa
danh từng là config.DIA_DANH_KY "Việt Yên" cho mọi địa bàn): địa bàn có xã mới trong config.DIA_CHI_2_CAP → "Kính gửi: Ủy ban nhân dân
xã Cẩm Lý"; địa danh = tên có dấu của xã / phường (config.ten_co_dau) → "Cẩm Lý, ngày …". Địa bàn không cấu hình giữ dòng Kính gửi của
mẫu (Việt Yên ra như cũ). Trang Nhập đơn đăng ký (ui/core/don_dang_ky.py) lấy mặc định và cách thay từ đây.

Chạy trên kho Drive (qua bộ chạy chay_tren_kho.py): đọc thẳng Google Sheet sổ theo dõi trên kho bằng lớp bảng (doc_df — chuỗi như
read_excel(dtype=str)), không kéo sổ về máy; đơn cũ không kéo về vùng tạm nên dời thẳng trên Drive (giữ ID file).

Cách chạy (luôn kèm --dot <mã phiên> của phiên Bước 1; thiếu --dot thì mã phiên lấy theo giờ chạy — mỗi lần một thư mục phiên mới):
  python -X utf8 scripts/3_generate_forms.py --dot <mã phiên>
  python -X utf8 scripts/3_generate_forms.py --dot <mã phiên> --tracker data/<địa bàn>/theo_doi/THEO_DOI_GCN.xlsx --out-dir <thư mục>
"""

import argparse
import copy
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
import os
import re
import sys
import unicodedata
from datetime import datetime
from pathlib import Path

import pandas as pd
from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt, RGBColor

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402

PLACEHOLDER_RE = re.compile(r'\{\{[A-Z_]+\}\}')


def text(v):
    """Ô sổ theo dõi → chuỗi NFC đã strip (sổ gõ dấu tổ hợp vẫn khớp dropdown "Đã xác minh" / "Chưa cấp" / "Không" và gom cùng tên chủ);
    số nguyên không có '.0'."""
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return ''
    s = unicodedata.normalize('NFC', str(v)).strip()
    return s[:-2] if s.endswith('.0') and s[:-2].isdigit() else s


def safe_filename(s):
    return re.sub(r'[\\/:*?"<>|]+', '_', s).strip().replace(' ', '_')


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


def replace_placeholders(doc, data):
    """Replace placeholders trong document"""
    for paragraph in doc.paragraphs:
        if '{{TABLE_DANH_SACH}}' in paragraph.text:
            continue
        _replace_in_paragraph(paragraph, data)
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for paragraph in cell.paragraphs:
                    _replace_in_paragraph(paragraph, data)


def thay_doan(p, chu):
    """Thay chữ cả đoạn, giữ định dạng run đầu (như khi gom ô bị Word chia nhiều run)."""
    if p.runs:
        p.runs[0].text = chu
        for r in p.runs[1:]:
            r.text = ''
    else:
        p.add_run(chu)


def dat_kinh_gui(doc, noi_nhan):
    """Đoạn đầu tiên bắt đầu bằng "Kính gửi" (ba mẫu ghi cứng "Kính gửi: Ủy ban nhân dân phường Việt Yên") → "Kính gửi: <noi_nhan>",
    nơi nhận in đậm (11/11/2026, người dùng xem bản in trang Nhập đơn) — run riêng chép định dạng run đầu rồi bật đậm."""
    for p in doc.paragraphs:
        if p.text.strip().startswith('Kính gửi'):
            thay_doan(p, 'Kính gửi: ')
            r = p.add_run(noi_nhan)
            if p.runs[0]._r.rPr is not None:
                r._r.insert(0, copy.deepcopy(p.runs[0]._r.rPr))
            r.bold = True
            return


def kinh_gui_mac_dinh():
    """Chữ sau "Kính gửi:" theo địa bàn: config.DIA_CHI_2_CAP có xã mới ('Xã Cẩm Lý') → 'Ủy ban nhân dân xã Cẩm Lý'; địa bàn không cấu
    hình (Việt Yên) → '' — giữ chữ sẵn trong mẫu."""
    cap, _, ten = ((config.dia_chi_2_cap() or {}).get('xa_moi') or '').partition(' ')
    return f'Ủy ban nhân dân {cap.lower()} {ten}' if ten else ''


def dia_danh_mac_dinh():
    """Địa danh dòng ký ("Cẩm Lý, ngày … tháng … năm …"): tên có dấu của xã / phường đang làm (config.ten_co_dau); chưa chọn địa bàn →
    config.DIA_DANH_KY."""
    return config.ten_co_dau(config.DIA_BAN)[1] if config.DIA_BAN else config.DIA_DANH_KY


def remaining_placeholders(doc):
    found = set()
    for p in doc.paragraphs:
        found |= set(PLACEHOLDER_RE.findall(p.text))
    for t in doc.tables:
        for row in t.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    found |= set(PLACEHOLDER_RE.findall(p.text))
    return found


# Thụt trái của khối ký cuối bảng Danh sách các thửa đất: bảng rộng ~160 mm (bản in A4) / 166 mm (Word) → khối còn ~84–90 mm bên phải,
# đủ cho dòng dài nhất ("<địa danh>, ngày … tháng … năm …" ≈ 60–79 mm cỡ 11) không xuống dòng.
KHOI_KY_THUT_MM = 72
KHOI_KY_CACH_PT = 12            # khoảng cách từ dòng thửa cuối tới khối ký: một dòng chữ
_DONG_NGAY = re.compile(r'^[^\n]+, ngày [^\n]+ tháng [^\n]+ năm ')


def chuan_dong_ngay(doc):
    """Dòng "<địa danh>, ngày … tháng … năm …" của khối ký trên trang đơn (ô bảng ký cuối trang; mẫu Word để địa danh nghiêng, chữ
    "ngày / tháng / năm" đứng, số in đậm): đưa về thể thức văn bản hành chính (Nghị định 30/2020/NĐ-CP, Phụ lục I — địa danh và thời
    gian: chữ in thường, kiểu nghiêng) — cả dòng nghiêng, không đậm, giống dòng ngày của khối ký cuối bảng Danh sách các thửa đất
    (người dùng 11/11/2026: "format chuẩn giấy tờ hành chính nhà nước nhé"). Chỉ đổi các run của dòng đầu đoạn (tới chỗ xuống dòng);
    "Người kê khai" đậm và hai dòng chú thích nghiêng giữ nguyên. Trả số đoạn đã sửa."""
    n = 0
    for t in doc.tables:
        for o in (c for r in t.rows for c in r.cells):
            for p in o.paragraphs:
                if not _DONG_NGAY.match(p.text):
                    continue
                for r in p.runs:
                    if '\n' in r.text:
                        break
                    r.italic, r.bold = True, None
                n += 1
    return n


def bo_vien_o(cell, canh=('left', 'bottom', 'right')):
    """Tắt viền các cạnh `canh` của một ô bảng (w:tcBorders … val="nil", đè viền của kiểu Table Grid). Dùng cho dòng ký cuối bảng Danh sách
    các thửa đất: giữ cạnh trên (là đường kẻ dưới của dòng thửa cuối), bỏ trái / dưới / phải để khối ký nằm ngoài khung bảng."""
    tc_pr = cell._tc.get_or_add_tcPr()
    vien = tc_pr.find(qn('w:tcBorders'))
    if vien is None:
        vien = OxmlElement('w:tcBorders')
        tc_pr.insert_element_before(vien, 'w:shd', 'w:noWrap', 'w:tcMar', 'w:textDirection', 'w:tcFitText', 'w:vAlign', 'w:hideMark',
                                    'w:headers', 'w:cellIns', 'w:cellDel', 'w:cellMerge', 'w:tcPrChange')
    for c in ('top', 'left', 'bottom', 'right'):               # đúng thứ tự phần tử con của tcBorders
        if c in canh:
            o = vien.find(qn(f'w:{c}'))
            if o is None:
                o = OxmlElement(f'w:{c}')
                vien.append(o)
            o.set(qn('w:val'), 'nil')


def so_ngay(n):
    """Số chỉ ngày trên dòng ký theo Nghị định 30/2020/NĐ-CP (Phụ lục I): ngày nhỏ hơn 10 ghi thêm số 0 ("ngày 05")."""
    return f'{int(n):02d}'


def so_thang(n):
    """Số chỉ tháng theo Nghị định 30/2020/NĐ-CP: tháng 1, 2 ghi thêm số 0 ("tháng 01", "tháng 02"), các tháng khác giữ nguyên ("tháng 3")
    — tránh sửa thành tháng 11, 12 (14/11/2026, học từ CamScan_v2)."""
    n = int(n)
    return f'{n:02d}' if n < 3 else str(n)


def create_land_table(doc, land_list, ngay, thang, nam, dia_danh=None, mau_dia_chi=RGBColor(255, 0, 0)):
    """Tạo bảng danh sách thửa đất cho template nhiều thửa. dia_danh: địa danh dòng ký cuối bảng (mặc định theo địa bàn — dia_danh_mac_dinh);
    mau_dia_chi: màu chữ cột Địa chỉ (Bước 3 tô đỏ; None = màu chữ thường — trang Nhập đơn đăng ký in cho người dân ký)."""
    table_placeholder = None
    for para in doc.paragraphs:
        if '{{TABLE_DANH_SACH}}' in para.text:
            table_placeholder = para
            break
    if not table_placeholder:
        return

    table_placeholder.clear()

    total_rows = 2 + len(land_list) + 1
    table = doc.add_table(rows=total_rows, cols=8)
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
        # Địa chỉ - màu đỏ (mau_dia_chi)
        p = cells[3].paragraphs[0]
        p.clear()
        run = p.add_run(str(land['dia_chi']))
        if mau_dia_chi is not None:
            run.font.color.rgb = mau_dia_chi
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
    bo_vien_o(merged_cell)          # khối ký không kẻ khung (người dùng 11/11/2026: "phần này k có border nhé")
    p = merged_cell.paragraphs[0]
    # Khối ký nằm nửa phải trang, bốn dòng thẳng tâm với nhau như khối ký ở trang đơn (người dùng 11/11/2026: "center người kê khai đi"
    # — trước là canh phải, dòng dài dòng ngắn lệch nhau): canh giữa + thụt trái KHOI_KY_THUT_MM.
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.left_indent = Mm(KHOI_KY_THUT_MM)
    p.paragraph_format.space_before = Pt(KHOI_KY_CACH_PT)       # cách bảng một dòng (người dùng 11/11/2026: "hơi sát vs table")
    # dòng địa danh, ngày tháng năm: in nghiêng cả dòng, không đậm — thể thức văn bản hành chính (Nghị định 30/2020/NĐ-CP, Phụ lục I)
    p.add_run(f'{dia_danh or dia_danh_mac_dinh()}, ngày {so_ngay(ngay)} tháng {so_thang(thang)} năm {nam}').italic = True
    p.add_run('\n')
    run = p.add_run('Người kê khai')
    run.bold = True
    p.add_run('\n')
    p.add_run('(Người sử dụng đất/Người quản lý đất)').italic = True
    p.add_run('\n')
    p.add_run('(Ký và ghi rõ họ tên)').italic = True


# ----------------------------------------------------------------------------
# Dữ liệu từ bảng theo dõi
# ----------------------------------------------------------------------------
CHO_VIET_TAY = '…' * 24          # phần người dân tự viết trên đơn in (CCCD, địa chỉ, điện thoại)
CHO_NAM_SINH = '…' * 6           # năm sinh (PL01 (2)) — sổ không theo dõi, người dân viết tay
CHO_DT = '…' * 3                 # diện tích sử dụng chung / quản lý (PL01 (6)) — viết tay khi có


def so_dien_tich(v):
    """Chữ diện tích ("1436,3", "1436.3", "1.436,3", "300") → Decimal; không phải số / trống → None."""
    s = unicodedata.normalize('NFC', str(v if v is not None else '')).strip().replace(' ', '')
    if not s:
        return None
    if s.count('.') > 1 or (',' in s and '.' in s and s.find('.') < s.find(',')):
        s = s.replace('.', '')                         # dấu chấm phân nghìn
    try:
        x = Decimal(s.replace(',', '.'))
    except InvalidOperation:
        return None
    return x if x.is_finite() else None


def in_dien_tich(x):
    """Decimal → chữ diện tích trên đơn: làm tròn MỘT chữ số thập phân, dấu phẩy ('300,0') — hướng dẫn (6) của mẫu đơn PL01."""
    return f'{x.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP):f}'.replace('.', ',')


def dien_tich_in(v):
    """Ô diện tích → chữ in: số → in_dien_tich; chữ khác giữ nguyên."""
    x = so_dien_tich(v)
    return in_dien_tich(x) if x is not None else text(v)


def person_data(row, now, dia_danh):
    return {
        '{{HO_TEN}}': text(row['Chủ sử dụng xác minh']).upper(),
        '{{NAM_SINH}}': CHO_NAM_SINH,
        '{{SO_CCCD}}': CHO_VIET_TAY,
        '{{DIA_CHI_CHU}}': CHO_VIET_TAY,
        '{{DIEN_THOAI}}': CHO_VIET_TAY,
        '{{EMAIL}}': '',
        '{{DIA_DANH}}': dia_danh,
        '{{NGAY}}': so_ngay(now.day),
        '{{THANG}}': so_thang(now.month),
        '{{NAM}}': str(now.year),
    }


def parcel_data(row):
    return {
        '{{SO_THUA}}': text(row['Số thứ tự thửa đất']),
        '{{SO_TO}}': text(row['Số tờ bản đồ']),
        '{{DIA_CHI_THUA}}': text(row['Địa chỉ thửa đất chi tiết']),
        '{{DIEN_TICH}}': dien_tich_in(row['Diện tích']),
        '{{DT_CHUNG}}': CHO_DT,                        # sổ không tách chung / riêng: chung viết tay, riêng = cả thửa
        '{{DT_RIENG}}': dien_tich_in(row['Diện tích']),
        '{{DT_QUAN_LY}}': CHO_DT,
        '{{LOAI_DAT}}': text(row['Mã loại đất']),
        # Sổ không theo dõi thời điểm / thời hạn / nguồn gốc: để trống cho người dân viết tay, không điền giả định
        '{{THOI_DIEM}}': '',
        '{{THOI_HAN}}': '',
        '{{NGUON_GOC}}': '',
    }


def eligibility(row):
    """Trả về '' nếu đủ điều kiện tạo đơn, ngược lại trả lý do."""
    reasons = []
    if text(row['Xác minh chủ']) != 'Đã xác minh':
        reasons.append('Chưa xác minh chủ')
    gcn = text(row['Tình trạng cấp GCN'])
    if gcn != 'Chưa cấp':
        reasons.append('Đã cấp GCN (rà soát thủ tục riêng nếu báo mất/hư hỏng)' if gcn == 'Đã cấp'
                       else 'Chưa xác minh tình trạng cấp GCN')
    required = ['Chủ sử dụng xác minh', 'Số tờ bản đồ', 'Số thứ tự thửa đất', 'Diện tích', 'Địa chỉ thửa đất chi tiết', 'Mã loại đất']
    missing = [c for c in required if not text(row.get(c))]
    if missing:
        reasons.append('Thiếu: ' + ', '.join(missing))
    ma = text(row.get('Mã loại đất')).upper()
    if text(row['Loại đất']) == 'Đất ở' and ma and ma not in ('ONT', 'ODT'):
        reasons.append(f'Mã loại đất "{ma}" không phải ONT/ODT (mã ghép phải tách rõ trước khi tạo đơn đất ở)')
    if text(row['Loại đất']) not in ('Đất ở', 'Đất nông nghiệp'):
        reasons.append(f'Loại đất "{text(row["Loại đất"])}" ngoài phạm vi ba mẫu')
    return '; '.join(reasons)


NGAY_LAP_RE = re.compile(r'ngày\s*\d{1,2}\s*tháng\s*\d{1,2}\s*năm\s*\d{4}')


def van_ban(doc):
    """Chữ của đơn (đoạn + ô bảng), bỏ ngày lập đơn — để so đơn đang có với bản vừa sinh (chạy lại hôm khác không tính là khác)."""
    chu = [p.text for p in doc.paragraphs] + [c.text for t in doc.tables for r in t.rows for c in r.cells]
    return [NGAY_LAP_RE.sub('ngày … tháng … năm …', x) for x in chu]


def ten_rieng(d, name, moi, phan_biet):
    """Đường dẫn đơn chưa dùng trong lần chạy này (moi): hai đơn ra cùng tên file (cùng tên chủ ở hai xã cũ) thì đơn sau thêm
    _<phan_biet> (Xã 3 cấp), vẫn trùng thì _2, _3… — không đè đơn trước."""
    p = d / name
    if p not in moi:
        return p
    goc, i = f'{p.stem}_{phan_biet}', 2
    p = d / f'{goc}.docx'
    while p in moi:
        p, i = d / f'{goc}_{i}.docx', i + 1
    print(f'   ⚠ {name}: hai đơn trùng tên file (cùng tên chủ) — đơn sau ghi là {p.name}')
    return p


def nhom_chu(row):
    """Khóa gộp đơn nông nghiệp nhiều thửa: (Xã 3 cấp — xã cũ, tên chủ xác minh viết hoa, gộp khoảng trắng)."""
    return text(row.get('Xã 3 cấp')), ' '.join(text(row['Chủ sử dụng xác minh']).upper().split())


def generate(template_path, data, out_path, land_list=None, now=None, cu_dir=None, kinh_gui=''):
    """Sinh đơn từ mẫu rồi ghi out_path. kinh_gui: chữ sau "Kính gửi:" ('' = giữ dòng của mẫu); địa danh dòng ký cuối bảng thửa = ô
    {{DIA_DANH}} của data. cu_dir: đơn cùng tên đang có mà chữ khác bản vừa sinh (sửa tay trong Word) thì dời sang
    cu_dir/<thư mục>/ trước khi ghi, không đè. → True khi đã dời đơn cũ."""
    if not template_path.exists():
        raise SystemExit(f'✗ Thiếu mẫu: {template_path}')
    doc = Document(template_path)
    if kinh_gui:
        dat_kinh_gui(doc, kinh_gui)
    replace_placeholders(doc, data)
    chuan_dong_ngay(doc)
    if land_list is not None:
        create_land_table(doc, land_list, now.day, now.month, now.year, dia_danh=data.get('{{DIA_DANH}}'))
    left = remaining_placeholders(doc)
    if left:
        raise RuntimeError(f'Còn placeholder chưa thay: {sorted(left)}')
    doi = False
    if cu_dir is not None and out_path.exists():
        try:
            doi = van_ban(Document(out_path)) != van_ban(doc)
        except Exception:  # noqa: BLE001 — đơn đang có không mở được (hỏng, không phải .docx): giữ lại bản đó
            doi = True
        if doi:
            (cu_dir / out_path.parent.name).mkdir(parents=True, exist_ok=True)
            os.replace(out_path, cu_dir / out_path.parent.name / out_path.name)
    doc.save(out_path)
    return doi


def doi_don_cu(dirs, moi, cu_dir):
    """Đơn .docx trong các thư mục đơn mà lần chạy này không tạo lại (moi: tập đường dẫn vừa tạo) → cu_dir/<thư mục>/, không xóa.
    → (số đơn đã dời, [lỗi]) — đơn đang mở trong Word không dời được thì báo lỗi, để nguyên."""
    da, loi = 0, []
    for d in dirs.values():
        for f in sorted(d.glob('*.docx')):
            if f in moi or f.name.startswith('~$'):
                continue
            try:
                (cu_dir / d.name).mkdir(parents=True, exist_ok=True)
                os.replace(f, cu_dir / d.name / f.name)
                da += 1
            except OSError as e:
                loi.append(f'{f.name}: {e}')
    return da, loi


def doi_don_cu_kho(k, goc, dirs, moi, cu_ten):
    """Như doi_don_cu, trên kho: bộ chạy không kéo đơn cũ về vùng tạm nên dời thẳng trên Drive vào <goc>/<cu_ten>/<thư mục>/
    (goc: đường dẫn logic của bieu_mau/ của phiên; giữ ID file, người sửa dời được file của kho)."""
    from kho import dinh_danh as dd
    from kho.loi import KhoLoi
    da, loi = 0, []
    for d in dirs.values():
        ten_moi = {unicodedata.normalize('NFC', f.name) for f in moi if f.parent == d}
        for x in k.liet_ke(f'{goc}/{d.name}'):
            ten = dd.ten(x.duong_dan)
            if x.kieu != dd.NHI_PHAN or not ten.lower().endswith('.docx') or unicodedata.normalize('NFC', ten) in ten_moi:
                continue
            try:
                k.di_chuyen(x.duong_dan, f'{goc}/{cu_ten}/{d.name}/{ten}')
                da += 1
            except KhoLoi as e:
                loi.append(f'{ten}: {e}')
    return da, loi


def _buoc2():
    """Module Bước 2 (tên bắt đầu bằng số nên nạp bằng importlib theo tên module): cột và cách đọc sổ trên kho."""
    import importlib
    return importlib.import_module('2_gcn_tracker')


def main():
    parser = argparse.ArgumentParser(description='Bước 3: tạo đơn đăng ký Word')
    parser.add_argument('--tracker', default=None, help='Sổ theo dõi (mặc định theo_doi/THEO_DOI_GCN.xlsx của địa bàn)')
    parser.add_argument('--dot', '--phien', '--run-id', dest='run_id', default=datetime.now().strftime('%Y%m%d_%H%M%S'),
                        help='Mã phiên; đơn Word vào data/<dia_ban>/dot/<mã phiên>/bieu_mau/')
    parser.add_argument('--out-dir', default=None, help='Thư mục đơn (mặc định dot/<mã phiên>/bieu_mau/)')
    config.them_tham_so_dia_ban(parser)
    args = parser.parse_args()
    import kho
    tren_kho = kho.tren_kho() and not args.tracker              # trong bộ chạy kho: đọc Google Sheet sổ trên kho
    if args.dia_ban or not (args.tracker and args.out_dir):     # --dia-ban luôn áp: địa bàn quyết định dòng Kính gửi, địa danh
        config.ap_dung_dia_ban(args)
    args.tracker = args.tracker or str(config.THEO_DOI_PATH)
    args.out_dir = args.out_dir or str(config.thu_muc_dot(args.run_id)['BIEU_MAU'])

    print('=' * 80)
    print('BƯỚC 3: TẠO ĐƠN ĐĂNG KÝ ĐẤT ĐAI')
    print('=' * 80)
    kn = None                                                     # (Kho, Bang) trong bộ chạy kho: đọc sổ, dời đơn cũ trên Drive
    if kho.tren_kho():
        from kho.loi import KhoLoi
        try:
            kn = kho.mo_kho_bang()
            if tren_kho:
                df, t = _buoc2().doc_so_kho(*kn, config.DIA_BAN)
        except KhoLoi as e:
            raise SystemExit(f'✗ {e}') from None
    if tren_kho:
        df = df.dropna(how='all')
        print(f'\n📂 Google Sheet {t.duong_dan} trên kho: {len(df)} thửa')
    else:
        tracker = Path(args.tracker)
        if not tracker.exists():
            raise SystemExit(f'✗ Không thấy bảng theo dõi {tracker}')
        with pd.ExcelFile(tracker) as x:
            if 'THEO DÕI' not in x.sheet_names:
                raise SystemExit(f'✗ Sổ {tracker.name} không có sheet "THEO DÕI" (sheet bị đổi tên / xóa trong Excel?) — đặt lại tên sheet, '
                                 f'hoặc lấy bản trong theo_doi/sao_luu/')
            df = x.parse('THEO DÕI', dtype=str).dropna(how='all')
        print(f'\n📂 {tracker}: {len(df)} thửa')
    thieu_cot = [c for c in ('Mã tờ-thửa', 'Xác minh chủ', 'Tình trạng cấp GCN', 'Loại đất', 'Chủ sử dụng xác minh') if c not in df.columns]
    if thieu_cot:                                   # sổ cấu trúc cũ / tiêu đề bị sửa: câu tiếng Việt thay cho KeyError thô (11/11/2026)
        raise SystemExit(f'✗ Sổ theo dõi thiếu cột {", ".join(thieu_cot)} — chạy Bước 2 một lần để chuyển sổ sang cấu trúc mới rồi chạy lại')

    out_dir = Path(args.out_dir)
    dirs = {
        'dat_o': out_dir / 'dat_o',
        'nn1': out_dir / 'nong_nghiep_1chu1thua',
        'nnN': out_dir / 'nong_nghiep_1chunhieuthua',
    }
    for d in dirs.values():
        d.mkdir(parents=True, exist_ok=True)
    now = datetime.now()
    kinh_gui, dia_danh = kinh_gui_mac_dinh(), dia_danh_mac_dinh()     # theo địa bàn — Việt Yên: '' (giữ dòng của mẫu), "Việt Yên"
    print(f'   Kính gửi: {kinh_gui or "giữ chữ của mẫu"} — dòng ký: {dia_danh}, ngày …')

    skipped = []
    eligible = []
    for _, row in df.iterrows():
        why = eligibility(row)
        if why:
            skipped.append({'Mã tờ-thửa': text(row['Mã tờ-thửa']), 'Loại đất': text(row['Loại đất']),
                            'Chủ sử dụng xác minh': text(row['Chủ sử dụng xác minh']), 'Lý do chưa tạo': why})
        else:
            eligible.append(row)
    print(f'   Đủ điều kiện: {len(eligible)}; chưa tạo: {len(skipped)}')

    created = {'dat_o': 0, 'nn1': 0, 'nnN': 0}
    moi = set()                                                   # đơn lần này tạo — mọi đơn khác trong thư mục đơn là đơn cũ
    errors = []
    cu_ten = f'_cu_{now:%Y%m%d_%H%M%S}'
    cu_dir, doi_sua = out_dir / cu_ten, 0                        # đơn cùng tên đang có mà khác bản vừa sinh (sửa tay) → cu_dir

    # Đất ở: mỗi thửa một mẫu
    dat_o = [r for r in eligible if text(r['Loại đất']) == 'Đất ở']
    for row in dat_o:
        data = {**person_data(row, now, dia_danh), **parcel_data(row)}
        name = f"Don_{safe_filename(text(row['Chủ sử dụng xác minh']))}_To{data['{{SO_TO}}']}_Thua{data['{{SO_THUA}}']}.docx"
        try:
            don = ten_rieng(dirs['dat_o'], name, moi, safe_filename(text(row.get('Xã 3 cấp'))))
            doi_sua += generate(config.WORD_DAT_O, data, don, cu_dir=cu_dir, kinh_gui=kinh_gui)
            moi.add(don)
            created['dat_o'] += 1
        except Exception as e:  # noqa: BLE001
            errors.append({'Mã tờ-thửa': text(row['Mã tờ-thửa']), 'Lỗi': str(e)})

    # Nông nghiệp: gộp theo tên chủ xác minh trong cùng xã cũ — Xã 3 cấp (sổ không còn Số CCCD, TDP — người dùng chốt 06/11/2026)
    nn = [r for r in eligible if text(r['Loại đất']) == 'Đất nông nghiệp']
    groups = {}
    for row in nn:
        groups.setdefault(nhom_chu(row), []).append(row)
    for (xa3, _), rows in groups.items():
        first = rows[0]
        try:
            if len(rows) == 1:
                data = {**person_data(first, now, dia_danh), **parcel_data(first)}
                name = f"Don_{safe_filename(text(first['Chủ sử dụng xác minh']))}_To{data['{{SO_TO}}']}_Thua{data['{{SO_THUA}}']}.docx"
                don = ten_rieng(dirs['nn1'], name, moi, safe_filename(xa3))
                doi_sua += generate(config.WORD_NN_1_THUA, data, don, cu_dir=cu_dir, kinh_gui=kinh_gui)
                moi.add(don)
                created['nn1'] += 1
            else:
                land_list = [{
                    'so_thua': text(r['Số thứ tự thửa đất']), 'so_to': text(r['Số tờ bản đồ']),
                    'dia_chi': text(r['Địa chỉ thửa đất chi tiết']), 'dien_tich': dien_tich_in(r['Diện tích']),
                    'loai_dat': text(r['Mã loại đất']), 'thoi_han': '', 'nguon_goc': '',
                } for r in rows]
                data = {**person_data(first, now, dia_danh), '{{SO_LUONG_THUA}}': str(len(rows))}
                name = f"Don_{safe_filename(text(first['Chủ sử dụng xác minh']))}_{len(rows)}_thua.docx"
                don = ten_rieng(dirs['nnN'], name, moi, safe_filename(xa3))
                doi_sua += generate(config.WORD_NN_NHIEU_THUA, data, don, land_list=land_list, now=now, cu_dir=cu_dir,
                                    kinh_gui=kinh_gui)
                moi.add(don)
                created['nnN'] += 1
        except Exception as e:  # noqa: BLE001
            errors.append({'Mã tờ-thửa': ', '.join(text(r['Mã tờ-thửa']) for r in rows), 'Lỗi': str(e)})

    # Đơn cũ không tạo lại (thửa không còn đủ điều kiện, đổi tên chủ, tạo lỗi) → bieu_mau/_cu_<giờ>/, không để lẫn với đơn hiện hành
    noi_cu, da_doi, loi_doi = cu_dir, 0, []
    if kn is None:
        da_doi, loi_doi = doi_don_cu(dirs, moi, out_dir / cu_ten)
    else:
        try:
            goc = Path(out_dir).resolve().relative_to(Path(config.DATA_DIR).resolve()).as_posix()
        except ValueError:
            goc = None                                            # --out-dir ngoài cây data/: không phải bieu_mau/ của phiên trên kho
        if goc:
            noi_cu = f'{goc}/{cu_ten} trên kho'
            da_doi, loi_doi = doi_don_cu_kho(kn[0], goc, dirs, moi, cu_ten)

    report = out_dir / f'LY_DO_CHUA_TAO_{args.run_id}.xlsx'
    # ghi qua file tạm rồi đổi tên (như PHAN_LOAI_DAT của Bước 1): ExcelWriter cắt file về 0 byte lúc mở — Dừng giữa chừng hay file
    # đang mở trong Excel không để lại file 0 byte làm tinh_trang vỡ BadZipFile; đang mở trong Excel thì báo câu tiếng Việt (11/11/2026)
    tam = report.with_name(f'{report.stem}.{os.getpid()}.tmp')
    try:
        with open(tam, 'wb') as fh, pd.ExcelWriter(fh, engine='openpyxl') as writer:
            pd.DataFrame(skipped, columns=['Mã tờ-thửa', 'Loại đất', 'Chủ sử dụng xác minh', 'Lý do chưa tạo']) \
                .to_excel(writer, sheet_name='Chưa tạo', index=False)
            pd.DataFrame(errors, columns=['Mã tờ-thửa', 'Lỗi']).to_excel(writer, sheet_name='Lỗi', index=False)
        try:
            os.replace(tam, report)
        except PermissionError:
            raise SystemExit(f'✗ Không ghi được {report.name} — đang mở trong Excel? Đóng rồi chạy lại Bước 3 (đơn đã tạo vẫn còn)') from None
    finally:
        tam.unlink(missing_ok=True)

    print('\n' + '=' * 80)
    print('✅ HOÀN THÀNH')
    print(f'📁 Đất ở: {dirs["dat_o"]} ({created["dat_o"]} đơn)')
    print(f'📁 NN 1 chủ 1 thửa: {dirs["nn1"]} ({created["nn1"]} đơn)')
    print(f'📁 NN 1 chủ nhiều thửa: {dirs["nnN"]} ({created["nnN"]} đơn)')
    print(f'📄 Lý do chưa tạo / lỗi: {report} ({len(skipped)} chưa tạo, {len(errors)} lỗi)')
    if da_doi:
        print(f'↪ {da_doi} đơn cũ không tạo lại lần này (thửa không còn đủ điều kiện, đổi tên chủ, tạo lỗi) dời sang {noi_cu}')
    if doi_sua:
        print(f'↪ {doi_sua} đơn đang có khác bản vừa tạo (sửa tay trong Word?) dời sang {cu_dir} trước khi ghi đơn mới')
    for x in loi_doi:
        print(f'   ⚠ Không dời được đơn cũ {x}')
    print('=' * 80)


if __name__ == '__main__':
    main()
