"""
Báo cáo công việc hằng ngày cho xã / phường: file Excel dựng từ mẫu trong code (create_template — theo khung file "BÁO CÁO CÔNG VIỆC" người dùng
gửi 12/11/2026, thay mẫu "BÁO CÁO HẰNG NGÀY" mỗi ngày một dòng của 09/11/2026): sheet TỔNG HỢP mỗi thôn / TDP một dòng lấy số từ sheet
thôn bằng công thức, mỗi thôn / TDP trong thon.json một sheet sáu dòng loại đất. File tự tạo khi địa bàn chưa có (tab Báo cáo ngày của
trang Tiến độ hoặc lượt chạy đầu), rồi mỗi lượt ghi đè số LŨY KẾ đến lúc chạy của từng thôn — không còn dòng theo ngày.

Sheet thôn, dòng 7–12 = Đất ở có chủ / không chủ, Đất NN có chủ / không chủ, Đất khác có chủ / không có chủ:
  C  Tổng phải làm           thửa của danh sách phân loại Bước 1 thuộc thôn, theo loại đó. Thửa thuộc thôn theo TỜ BẢN ĐỒ của thôn — cùng
                             quy tắc với Bước 1 chế độ Tách theo thôn (config.village_of_parcel; người dùng 17/11/2026: "Tổng phân khai là danh
                             sách phân loại của chúng ta phân loại theo thôn, dựa trên tờ bản đồ"): thửa ở tờ chung tính cho MỌI thôn có tờ
                             đó, thửa khớp một thôn cũ tách tính cho mọi thôn mới khai thôn cũ ấy — nên cộng các thôn có thể lớn hơn số
                             thửa của danh sách. Đất ở / NN theo sheet của file phân loại (Có chủ / Chưa có chủ); sheet Đất UBND + Đất khác
                             gộp làm "Đất khác": đã có tên chủ (kể cả quy chủ trên bản đồ) → có chủ, chưa → không có chủ.
  D  Thu thập (GCN, CCCD)    thửa ghi trên GCN của hồ sơ đã thu: mỗi (hồ sơ, tờ, thửa) có dòng chưa Loại bỏ trong bảng rà soát tính 1.
  E  Hoàn thiện (Biểu 01)    trong đó mọi dòng rà soát của thửa đã đặt "Đã kiểm".
  F  Thu thập Đơn đăng ký    như D, với dòng đơn ĐKĐĐ.        G  Hoàn thiện Đơn đăng ký: như E, với dòng đơn.
     D–G đếm theo THỬA TRÊN HỒ SƠ, không cần khớp danh sách Bước 1 (người dùng chốt 12/11/2026 — Cẩm Lý 2.500 hồ sơ GCN chỉ 182 thửa
     khớp vì số thửa trên GCN cũ không trùng bản đồ mới). Thôn của thửa trên hồ sơ (mỗi thửa MỘT thôn) = thôn của
     PHIÊN OCR đã thu hồ sơ (18/11/2026 — trước đó gán theo số tờ trên giấy: số tờ nhiều chỗ là số tờ xã cũ, trùng số với tờ hiện
     hành của thôn khác, nên thôn chưa quét hồ sơ nào vẫn có số); phiên không mang tên một thôn của địa bàn thì mới theo tờ. Thửa khớp
     danh sách Bước 1 vào dòng loại đất của danh sách — trừ khi tờ của thửa thuộc thôn khác hẳn thôn đã thu (chưa coi là khớp); thửa
     CHƯA KHỚP danh sách vào dòng 13 "Chưa khớp danh sách phân khai" (người dùng 17/11/2026: "thêm cả phần không
     trong danh sách phân khai nữa" — trước đó xếp theo mã loại đất trên giấy vào dòng "có chủ", lẫn với phần trong danh sách).
  H, I  Đã bàn giao VPĐK     TỰ ĐẾM từ sổ bàn giao (ban_giao.py, 14/11/2026): thửa trên hồ sơ (như D / F) có mã hồ sơ trong
                             data/<địa bàn>/ban_giao/handover_count.xlsx — H hồ sơ GCN, I đơn ĐKĐĐ; ô tự đếm nền xám (FROM_TEMPLATE). Số NHẬP TAY
                             (tab Báo cáo ngày, hoặc gõ đè trong Excel) thắng: lượt chạy chỉ ghi ô trống và ô xám còn đúng số lượt trước
                             tự đếm (bao_cao_ngay.json "tu_dem"); xóa số tay trên trang → ô về tự đếm. Sổ không đọc được → không đụng H, I.
  J  Còn lại phải làm        công thức C − H − I.     K  Ngày thực hiện: ngày gần nhất số D–I của dòng đổi.
Dòng 13 "Chưa khớp danh sách phân khai" (18/11/2026 đổi tên từ "Ngoài danh sách phân khai" — phần lớn các thửa này chưa đối chiếu được
chứ không phải nằm ngoài phân khai): D–I như trên cho thửa trên hồ sơ chưa khớp được với danh sách phân loại; C và J để trống (không thuộc
phân khai nên không có "phải làm").
Dòng 14 TỔNG CỘNG: C–I cộng cột (cả dòng 13), J = cộng J sáu dòng loại đất — Còn lại phải làm chỉ tính phần TRONG danh sách.
Sheet TỔNG HỢP: E Tổng phân khai 2026-2027 = dòng TỔNG CỘNG cột C của sheet thôn — TỰ TÍNH từ danh sách phân loại theo thôn (17/11/2026;
trước đó E = C + D nhập tay — file cũ được đổi công thức ở lượt chạy đầu); C, D Phân khai 2026 / 2027 vẫn NHẬP TAY, không bắt buộc, không
còn cộng vào E (danh sách chỉ có một con số, không tự chia theo năm được); F–M "Triển khai thực hiện — trong danh sách phân khai" = dòng
TỔNG CỘNG trừ dòng 13 của sheet thôn; N Còn phải làm = ô J dòng TỔNG CỘNG của sheet thôn (Tổng phân khai − đã bàn giao thuộc danh sách);
O–T khối "Chưa khớp danh sách phân khai" (17/11/2026) = dòng 13 của sheet thôn, cùng sáu cột Thu thập / Hoàn thiện / Đã bàn giao; H, I (hai
cột trống của mẫu) ẩn. Ô A2 "Kỳ theo dõi: …" nhập tay; chưa nhập thì lượt chạy tự ghi "đến dd/mm/yyyy" (ngày của lượt đó). Dưới dòng
TỔNG CỘNG có dòng "Ghi chú: …" (ghi lại mỗi lượt): danh sách có bao nhiêu thửa, bao nhiêu thửa ở tờ chung tính cho nhiều thôn, bao nhiêu
thửa ở tờ chưa gán thôn, bao nhiêu thửa trên hồ sơ chưa khớp danh sách. Dòng TỔNG CỘNG cộng cột, trừ E và N (18/11/2026): thửa ở tờ chung tính
cho nhiều thôn nên E = số thửa KHÔNG TRÙNG của danh sách đã về ít nhất một thôn (lượt chạy ghi thành số), N = E − L − M của dòng đó. File
tạo theo khung cũ được đổi sang khung này ở lượt chạy đầu (update_frame). Thửa thuộc thôn theo tờ bản đồ trong thon.json "to_ban_do" (phiên
Bước 1 chạy riêng cho thôn thì thửa của phiên đó ở tờ chưa gán cũng thuộc thôn); thửa ở tờ chưa gán thôn và thửa trên hồ sơ không xác
định được thôn không tính, có cảnh báo. Thôn chưa có thửa Bước 1 lẫn hồ sơ thì sheet giữ nguyên. Chỉ chế độ máy (như trang Tiến độ).
Hai sheet cuối file, DỰNG LẠI mỗi lượt ghi (17/11/2026): "TỜ BẢN ĐỒ THÔN CŨ" — mỗi thôn, tờ hiện hành của thôn, các thôn cũ gộp vào kèm xã
cũ, tờ theo số của xã cũ và tờ hiện hành tương ứng (thon.json "to_ban_do" / "old_village"); "QUY ĐỔI TỜ BẢN ĐỒ" — bảng quy đổi tờ xã cũ (3
cấp) → tờ hiện hành (2 cấp) của địa bàn (config.convert_sheet). Chưa khai thì dòng ghi "(chưa khai)".
Sheet cuối cùng "LƯU Ý" (18/11/2026, người dùng: "375 thửa ở tờ chưa gán thôn … không tính cho thôn nào — thêm vào 1 sheet lưu ý"), dựng
lại mỗi lượt CHẠY: thửa ở tờ chưa gán thôn (kèm số thửa của từng tờ), thửa ở tờ chung tính cho nhiều thôn, thửa trên hồ sơ chưa khớp danh sách
phân khai (kèm ba lý do: chưa có tờ / thửa bản đồ, số thửa không có trên tờ đó, tờ không có trong danh sách), thửa trên hồ sơ không
xác định được thôn, thôn chưa có số liệu — mỗi lưu ý một dòng: nội dung, số thửa, giải thích.

  python -X utf8 scripts/bao_cao_ngay.py                                        # địa bàn đang chọn: tạo file nếu chưa có, ghi số hôm nay
  python -X utf8 scripts/bao_cao_ngay.py --cai-lich [--gio 2]                   # máy quản trị: Task Scheduler 2 giờ/lần; --go-lich gỡ
  python -X utf8 scripts/bao_cao_ngay.py --lich                                 # một lượt mọi địa bàn đã có file, log data/_he_thong/bao_cao_ngay/<ngày>.log
File làm việc: data/<địa bàn>/bao_cao_ngay/BAO_CAO_CONG_VIEC.xlsx (+ bao_cao_ngay.json tóm tắt lần chạy cho tab Báo cáo ngày của trang Tiến độ).
Xong, nếu máy có LibreOffice thì tính thử công thức trên bản sao để bắt lỗi #REF! và in bảng TỔNG HỢP (--khong-tinh-lai bỏ).
"""

import argparse
import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import zipfile
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402
import excel_io  # noqa: E402
from kho import ten_may  # noqa: E402

OK, WARN, ERR = '✓', '⚠', '✗'
SHEET_TOTAL = 'TỔNG HỢP'
SIGN_PREFIX = 'Kỳ theo dõi:'                  # ô A2 của TỔNG HỢP: "Kỳ theo dõi: <chữ nhập tay>"; sheet thôn tham chiếu ô này
ROW_VILLAGE = 6                                # TỔNG HỢP: dòng thôn đầu tiên (dòng 3–5 là tiêu đề bảng)
DECLARATION_COLUMN = (3, 4)                       # TỔNG HỢP C, D: Phân khai 2026 / 2027 — nhập tay, không bắt buộc (không còn cộng vào E)
SOURCE_COLUMN_COUNT = 14                              # TỔNG HỢP: A–N là khung gốc của mẫu (H, I trống — ẩn); tiêu đề và ghi chú gộp ô A–N
TOTAL_COLUMN_COUNT = 20                             # TỔNG HỢP: thêm O–T khối "Chưa khớp danh sách phân khai" (17/11/2026)
# TỔNG HỢP: cột → cột của sheet thôn. F–M (trong danh sách phân khai) = dòng TỔNG CỘNG − dòng "Chưa khớp danh sách"; O–T = dòng "Chưa khớp danh
# sách"; E Tổng phân khai = ô C, N Còn phải làm = ô J của dòng TỔNG CỘNG (17/11/2026)
VILLAGE_CELL_IN_TOTAL = {6: 'D', 7: 'E', 10: 'F', 11: 'G', 12: 'H', 13: 'I'}
OUTSIDE_CELL_IN_TOTAL = {15: 'D', 16: 'E', 17: 'F', 18: 'G', 19: 'H', 20: 'I'}
NOTE_PREFIX = 'Ghi chú:'                 # TỔNG HỢP, ô A cách dòng TỔNG CỘNG một dòng: cách tính Tổng phân khai của lượt chạy gần nhất
SHEET_OLD_VILLAGE, CONVERSION_SHEET = 'TỜ BẢN ĐỒ THÔN CŨ', 'QUY ĐỔI TỜ BẢN ĐỒ'      # hai sheet cuối file, dựng lại mỗi lượt ghi
NOTE_SHEET = 'LƯU Ý'                        # sheet cuối cùng: các lưu ý của lượt chạy gần nhất (thửa ở tờ chưa gán thôn…) — 18/11/2026
SHEET_AUX = (SHEET_OLD_VILLAGE, CONVERSION_SHEET, NOTE_SHEET)      # sheet dựng bằng _sheet_aux — không phải sheet thôn, trang hiện thành bảng
ROW_COLUMN_AUX = 4                             # hai sheet đó: A1 tiêu đề, A2 chú thích, dòng 4 tên cột (cột A là STT), dữ liệu từ dòng 5
PENDING_DECLARE = '(chưa khai)'
CODE_OUTSIDE = 'ngoai'                           # dòng cuối của LAND_KIND: thửa trên hồ sơ KHÔNG có trong danh sách phân loại (17/11/2026)
LAND_KIND = (('o_co', 'Đất ở có chủ'), ('o_khong', 'Đất ở không chủ'), ('nn_co', 'Đất NN có chủ'), ('nn_khong', 'Đất NN không chủ'),
            ('khac_co', 'Đất khác có chủ'), ('khac_khong', 'Đất khác không có chủ'), (CODE_OUTSIDE, 'Chưa khớp danh sách phân khai'))
ROW_KIND = 7                                # sheet thôn: dòng loại đất đầu (7–12), dòng 13 Chưa khớp danh sách phân khai, dòng 14 TỔNG CỘNG
ROW_TOTAL = ROW_KIND + len(LAND_KIND)
ROW_OUTSIDE = ROW_TOTAL - 1                   # dòng trống trước TỔNG CỘNG của mẫu gốc — nay là dòng CODE_OUTSIDE
COLUMN_MACHINE = {'tong': 3, 'thu_gcn': 4, 'hoan_gcn': 5, 'thu_don': 6, 'hoan_don': 7}      # C–G: máy ghi đè mỗi lượt
MANUAL_COLUMN = {'giao_gcn': 8, 'giao_don': 9}     # H, I: Đã bàn giao VPĐK — nhập tay
COLUMN_REMAINING, COLUMN_DATE = 10, 11                   # J: còn lại phải làm (công thức); K: ngày thực hiện
VILLAGE_COLUMN_COUNT = 11
COLUMN_NAME = {'tong': 'tổng phải làm', 'thu_gcn': 'thu thập GCN', 'hoan_gcn': 'hoàn thiện Biểu 01', 'thu_don': 'thu thập đơn',
           'hoan_don': 'hoàn thiện đơn'}
# Vì sao một thửa trên hồ sơ chưa khớp danh sách phân loại (18/11/2026 — người dùng: "có tận 3000 hồ sơ ngoài danh sách phân khai cơ
# à"; phần lớn là chưa đối chiếu được chứ không phải nằm ngoài phân khai): mã → (nhãn ở sheet LƯU Ý, giải thích)
MISMATCH_REASON = {
    'thieu': ('Chưa có tờ / thửa bản đồ địa chính', 'Ô tờ / thửa bản đồ địa chính của dòng rà soát còn trống (hồ sơ GCN: cột V, W; đơn: '
              'cột T, U) nên chưa có gì để so với danh sách — điền ở trang Rà soát OCR rồi cập nhật lại.'),
    'lech_thua': ('Số thửa không có trên tờ đó của danh sách', 'Tờ có trong danh sách phân loại nhưng số thửa thì không — thường do số thửa '
                  'ghi trên GCN cũ không trùng số thửa của bản đồ hiện hành; cần đối chiếu từng hồ sơ.'),
    'lech_to': ('Tờ không có trong danh sách', 'Cả tờ bản đồ đó không có trong danh sách phân loại — có thể nằm ngoài phân khai, hoặc số tờ '
                'chưa quy đổi về tờ hiện hành.'),
    'thon_khac': ('Trùng thửa của danh sách nhưng ở tờ của {thon} khác', 'Số tờ + số thửa trên hồ sơ trùng một thửa của danh sách, nhưng tờ đó '
                  'thuộc {thon} khác với {thon} đã thu hồ sơ (không phải tờ chung với {thon} ấy) — thường do giấy ghi số tờ theo xã cũ, trùng số '
                  'với tờ hiện hành của {thon} khác; chưa coi là khớp, cần đối chiếu từng hồ sơ.'),   # {thon}: chữ thôn theo cấp (#1677), note_group điền
}
MISMATCH_REASON_SENTENCE = {'thieu': 'chưa có tờ / thửa bản đồ địa chính', 'lech_thua': 'có số thửa không có trên tờ đó của danh sách',
                       'lech_to': 'ở tờ không có trong danh sách',
                       'thon_khac': 'trùng thửa của danh sách nhưng ở tờ của thôn khác (có thể là số tờ xã cũ)'}   # vế của từng lý do trong
#                                                                                                    dòng "Ghi chú: …" của TỔNG HỢP
INNER_TITLE, OUTER_TITLE = 'Triển khai thực hiện — trong danh sách phân khai', 'Chưa khớp danh sách phân khai'     # TỔNG HỢP F3, O3
AUTO_SIGN_TEMPLATE = re.compile(r'đến \d{2}/\d{2}/\d{4}')       # kỳ theo dõi do lượt chạy tự ghi (chưa ai nhập tay) — lượt sau ghi lại ngày mới
SUMMARY_NAME = 'bao_cao_ngay.json'
VERSION = 3                                # của bao_cao_ngay.json; bản 2 (mẫu mỗi ngày một dòng) không đọc nữa
SCHEDULE_NAME = 'GTDD bao cao ngay'

# ---- mẫu (màu, chữ theo file người dùng gửi 12/11/2026)
FONT = 'Times New Roman'
HEADER_TEMPLATE, IMPORT_TEMPLATE, TOTAL_TEMPLATE, MEASURE_TEMPLATE = 'FAE2D5', 'FFF1D6', 'DDF4E5', 'FF0000'
FROM_TEMPLATE = 'EDEDED'                            # H, I tự đếm từ sổ bàn giao (14/11/2026) — nền xám phân biệt với số nhập tay (IMPORT_TEMPLATE)
DD_NUMBER, DD_DATE = '#,##0', 'd/m/yyyy'


def _progress():
    """ui/core/tien_do.py (thuần Python, không streamlit): đếm thửa Bước 1, đọc phiên — cùng quy tắc với trang Tiến độ."""
    ui = str(Path(config.PROJECT_ROOT) / 'ui')
    if ui not in sys.path:
        sys.path.insert(0, ui)
    from core import tien_do
    return tien_do


# ---------------------------------------------------------------- hàm thuần trên mẫu
def tdp_key(name):
    """Khóa ghép tên sheet ↔ thôn / TDP: bỏ tiền tố "TDP" / "Tổ dân phố", dấu cách thừa, NFC, không phân biệt hoa/thường."""
    return config.normalize_tdp(config.tdp_from_filename(name) or name)


def match_tdp_sheet(sheet_name):
    """{khóa thôn: tên sheet} của file, bỏ sheet TỔNG HỢP và hai sheet tờ bản đồ thôn cũ / quy đổi tờ; hai sheet cùng khóa → giữ sheet
    đầu. → (khớp, cảnh báo)."""
    match_value, side_report = {}, []
    no_village = {config.normalize_tdp(s) for s in (SHEET_TOTAL, *SHEET_AUX)}
    for name in sheet_name:
        if config.normalize_tdp(name) in no_village:                        # tên sheet gõ dấu tổ hợp / hoa thường khác vẫn nhận ra
            continue
        k = tdp_key(name)
        if not k:
            continue
        if k in match_value:
            side_report.append(f'sheet "{name}" trùng thôn / TDP với sheet "{match_value[k]}" — bỏ qua')
            continue
        match_value[k] = name
    return match_value, side_report


def sheet_name(name):
    """Tên sheet Excel hợp lệ từ tên thôn (≤ 31 ký tự, không []:*?/\\)."""
    for c in '[]:*?/\\':
        name = name.replace(c, ' ')
    return ' '.join(name.split())[:31]


def village_owner(commune_level_name):
    """Chữ gọi thôn theo cấp của địa bàn (config.commune_level_name): xã có 'Thôn', phường có 'TDP'; chưa biết → ''."""
    return {'Xã': 'Thôn', 'Phường': 'TDP'}.get(commune_level_name, '')


def _cell(ws, ref, value=None, *, bold=False, font_color=None, background=None, number_format=None, align=None, valign='center', wrap=False, border=True,
       text=False):
    """text: ô nhận chữ tự do (tên thôn, ô sheet phụ) — chữ '=…' giữ là ô chữ (excel_io.set_text), không thành công thức; công thức của
    báo cáo (tổng, tham chiếu) gán với text=False."""
    c = ws[ref] if isinstance(ref, str) else ws.cell(*ref)
    if value is not None:
        c.value = value
        if text:
            excel_io.as_text(c)
    c.font = Font(name=FONT, size=11, bold=bold, color=font_color)
    if background:
        c.fill = PatternFill('solid', fgColor=background)
    if number_format:
        c.number_format = number_format
    c.alignment = Alignment(horizontal=align, vertical=valign, wrap_text=wrap)
    if border:
        m = Side(style='thin')
        c.border = Border(left=m, right=m, top=m, bottom=m)
    return c


def _reference(name, o):
    return f"='{name.replace(chr(39), chr(39) * 2)}'!{o}"


def _header(ws, region, owner, **kw):
    """Ô tiêu đề bảng (gộp `vung` 'A3:A5' nếu là vùng): nền hồng nhạt, đậm, giữa, xuống dòng, viền mọi ô của vùng."""
    for row in ws[region] if ':' in region else ((ws[region],),):
        for c in row:
            _cell(ws, c.coordinate, bold=True, background=HEADER_TEMPLATE, align='center', wrap=True, **kw)
    if ':' in region:
        ws.merge_cells(region)
    ws[region.split(':')[0]].value = owner


def create_template(locality_name, village, commune_level_name='', sign=''):
    """Workbook báo cáo trắng theo khung 12/11/2026: sheet TỔNG HỢP + mỗi thôn trong `thon` một sheet (theo thứ tự). commune_level_name ('Xã' /
    'Phường' — config.commune_level_name) quyết định chữ "XÃ …" / "THÔN …" ở tiêu đề; ky → ô A2 "Kỳ theo dõi: …". Thôn trống → ValueError."""
    village = [t for t in village if str(t).strip()]
    if not village:
        raise ValueError(f'không có thôn / TDP nào để tạo sheet — {config.declared_locality_sentence("thon")}')
    locality_name, call = str(locality_name or '').strip(), village_owner(commune_level_name)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = SHEET_TOTAL
    last, row_total = ROW_VILLAGE + len(village) - 1, ROW_VILLAGE + len(village)
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=SOURCE_COLUMN_COUNT)
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=SOURCE_COLUMN_COUNT)
    _cell(ws, 'A1', f'BÁO CÁO TỔNG HỢP TIẾN ĐỘ CSDL ĐẤT ĐAI — {f"{commune_level_name} {locality_name}".strip().upper()}', bold=True, align='center', border=False)
    _cell(ws, 'A2', f'{SIGN_PREFIX} {sign}'.rstrip(), bold=True, align='center', border=False)
    for region, owner in (('A3:A5', 'STT'), ('B3:B5', {'Thôn': 'Tên thôn', 'TDP': 'Tên TDP'}.get(call, 'Tên thôn / TDP')), ('C3:C5', 'Phân khai\n 2026'), ('D3:D5', 'Phân khai \n2027'),
                      ('E3:E5', 'Tổng Phân khai 2026-2027'), ('F3:M3', INNER_TITLE), ('F4:G4', 'Đã cấp GCN'), ('H4', None),
                      ('I4', None), ('J4:K4', 'Đơn đăng ký'), ('L4:M4', 'Đã bàn giao \nVPĐK'), ('F5', 'Thu thập (GCN, CCCD)'),
                      ('G5', 'Hoàn thiện (Biểu 01)'), ('H5', None), ('I5', None), ('J5', 'Thu thập Đơn đăng ký'),
                      ('K5', 'Hoàn thiện Đơn đăng ký'), ('L5', 'Đã cấp GCN'), ('M5', 'Đơn đăng ký'), ('N3:N5', 'Còn phải làm')):
        _header(ws, region, owner)
    for r, height in ((3, 39), (4, 39), (5, 51)):
        ws.row_dimensions[r].height = height
    for i, t in enumerate(village):
        r = ROW_VILLAGE + i
        ws.row_dimensions[r].height = 24.75
        _cell(ws, (r, 1), i + 1, align='center')
        _cell(ws, (r, 2), t, text=True)
        for c in range(3, SOURCE_COLUMN_COUNT + 1):                          # công thức lấy số từ sheet thôn: update_frame
            _cell(ws, (r, c), number_format=DD_NUMBER)
    _cell(ws, (row_total, 1), bold=True)
    _cell(ws, (row_total, 2), 'TỔNG CỘNG', bold=True)
    for c in range(3, SOURCE_COLUMN_COUNT + 1):
        column = get_column_letter(c)                                   # H, I: cột trống của mẫu — không cộng
        _cell(ws, (row_total, c), None if c in (8, 9) else f'=SUM({column}{ROW_VILLAGE}:{column}{last})', bold=True, number_format=DD_NUMBER)
    for c, w in zip('ABCDEFGHIJKLMN', (4.2, 16, 9.4, 9.4, 11, 9.4, 10.4, 4, 4, 10.1, 10.4, 12.1, 12.6, 10.4)):
        ws.column_dimensions[c].width = w
    ws.freeze_panes = f'C{ROW_VILLAGE}'
    _print_page(ws)
    for t in village:
        _sheet_village(wb.create_sheet(sheet_name(t)), t, call)
    update_frame(wb)
    return wb


def _sheet_village(ws, village, call):
    ws.merge_cells('A1:K1')
    ws.merge_cells('A2:K2')
    _cell(ws, 'A1', f'THEO DÕI TIẾN ĐỘ — {f"{call} {village}".strip().upper()}', bold=True, align='left', border=False)
    _cell(ws, 'A2', _reference(SHEET_TOTAL, 'A2'), bold=True, align='left', border=False)
    for region, owner in (('A4:A6', 'STT'), ('B4:B6', 'Loại đất'), ('C4:C6', 'Tổng phải làm'), ('D4:I4', 'Triển khai thực hiện'),
                      ('D5:E5', 'Đã cấp GCN'), ('F5:G5', 'Đơn đăng ký'), ('H5:I5', 'Đã bàn giao \nVPĐK'), ('D6', 'Thu thập (GCN, CCCD)'),
                      ('E6', 'Hoàn thiện (Biểu 01)'), ('F6', 'Thu thập Đơn đăng ký'), ('G6', 'Hoàn thiện Đơn đăng ký'), ('H6', 'Đã cấp GCN'),
                      ('I6', 'Đơn đăng ký'), ('K4:K6', 'Ngày thực hiện')):
        _header(ws, region, owner)
    _header(ws, 'J4:J6', 'Còn lại phải làm', font_color=MEASURE_TEMPLATE)
    for r, height in ((4, 39), (5, 30), (6, 45), (ROW_TOTAL, 28.5)):
        ws.row_dimensions[r].height = height
    for i in range(len(LAND_KIND)):
        _row_kind(ws, i)
    for c in range(1, VILLAGE_COLUMN_COUNT + 1):
        _cell(ws, (ROW_TOTAL, c), bold=True, background=TOTAL_TEMPLATE, number_format=DD_NUMBER)
    ws.cell(ROW_TOTAL, 2).value = 'TỔNG CỘNG'
    _village_total_formula(ws)
    for c, w in zip('ABCDEFGHIJK', (4.5, 22, 11.9, 9.4, 10.4, 10.1, 10.4, 12.1, 12.6, 11, 14.6)):
        ws.column_dimensions[c].width = w
    _print_page(ws)


def _row_kind(ws, i):
    """Dòng thứ i của LOAI_DAT ở sheet thôn: STT, nhãn, ô số nền nhập, công thức Còn lại, ô ngày. Dòng Chưa khớp danh sách phân khai không
    thuộc phân khai: ô Tổng phải làm và Còn lại để trống."""
    (code, receive), r = LAND_KIND[i], ROW_KIND + i
    ws.row_dimensions[r].height = 21.75
    _cell(ws, (r, 1), i + 1, align='center')
    _cell(ws, (r, 2), receive, wrap=True)
    for k, c in list(COLUMN_MACHINE.items()) + list(MANUAL_COLUMN.items()):
        _cell(ws, (r, c), background=None if (code, k) == (CODE_OUTSIDE, 'tong') else IMPORT_TEMPLATE, number_format=DD_NUMBER)
    _cell(ws, (r, COLUMN_REMAINING), None if code == CODE_OUTSIDE else f'=C{r}-H{r}-I{r}', number_format=DD_NUMBER)
    _cell(ws, (r, COLUMN_DATE), background=IMPORT_TEMPLATE, number_format=DD_DATE)


def _village_total_formula(ws):
    """Dòng TỔNG CỘNG của sheet thôn: C–I cộng cột (cả dòng Chưa khớp danh sách), J cộng Còn lại của sáu dòng loại đất — chỉ phần trong
    danh sách phân khai."""
    for c in range(3, 10):
        column = get_column_letter(c)
        ws.cell(ROW_TOTAL, c).value = f'=SUM({column}{ROW_KIND}:{column}{ROW_OUTSIDE})'
    ws.cell(ROW_TOTAL, COLUMN_REMAINING).value = f'=SUM(J{ROW_KIND}:J{ROW_OUTSIDE - 1})'


def _print_page(ws):
    """In ngang, co vừa một trang ngang (bảng không tràn cột cuối sang trang sau)."""
    ws.page_setup.orientation = 'landscape'
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0


def _date(v):
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if isinstance(v, str):
        for template in ('%d/%m/%Y', '%Y-%m-%d'):
            try:
                return datetime.strptime(v.strip(), template).date()
            except ValueError:
                pass
    return None


def _number(v):
    """Số nguyên của một ô (trống / chữ / công thức → 0)."""
    try:
        return int(round(float(v))) if v not in (None, '') and not isinstance(v, bool) else 0
    except (TypeError, ValueError):
        return 0


def _manual_number(v):
    """Số nhập tay của một ô: trống → None (giữ "chưa nhập" khác 0)."""
    return _number(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _sheet_total(wb):
    name = next((s for s in wb.sheetnames if config.normalize_tdp(s) == config.normalize_tdp(SHEET_TOTAL)), None)
    if name is None:
        raise ValueError(f'file báo cáo không có sheet {SHEET_TOTAL} — không phải file theo mẫu hiện hành: đổi tên / xóa file để chương '
                         'trình tạo lại theo mẫu')
    return wb[name]


def row_total_box(ws):
    """{khóa thôn: số dòng} của sheet TỔNG HỢP (cột B từ dòng 6 tới trước dòng TỔNG CỘNG)."""
    out = {}
    for r in range(ROW_VILLAGE, ws.max_row + 1):
        name = ws.cell(r, 2).value
        if name in (None, ''):
            continue
        if config.normalize_tdp(str(name)) == config.normalize_tdp('TỔNG CỘNG'):
            break
        out.setdefault(tdp_key(str(name)), r)
    return out


def _set_date(ws, r, date):
    ws.cell(r, COLUMN_DATE).value = datetime(date.year, date.month, date.day)
    ws.cell(r, COLUMN_DATE).number_format = DD_DATE


def is_self_counted(c):
    """Ô H / I đang là số tự đếm (nền FROM_TEMPLATE)."""
    template = getattr(getattr(c.fill, 'fgColor', None), 'rgb', None)
    return isinstance(template, str) and template.upper().endswith(FROM_TEMPLATE)


def _background(c, template):
    c.fill = PatternFill('solid', fgColor=template)


def fill_village_sheet(ws, date, figures, from_count_old=None, from_count=None):
    """Ghi đè C–G các dòng của LOAI_DAT (sáu loại đất + Chưa khớp danh sách phân khai — dòng này không ghi C) bằng so_lieu {mã loại: {'tong', 'thu_gcn', 'hoan_gcn', 'thu_don', 'hoan_don'
    [, 'giao_gcn', 'giao_don' — tự đếm từ sổ bàn giao; không có khi chưa có sổ / sổ không đọc được]}}. H, I: ô trống, hoặc ô nền FROM_TEMPLATE
    còn đúng số lượt trước tự đếm (tu_dem_cu {mã loại: [H, I]} — không biết thì nhận mọi ô xám) → ghi số tự đếm, nền xám; ô khác là số
    nhập tay, giữ (ô xám mà số khác lượt trước = người gõ đè trong Excel → chuyển nền nhập tay). Dòng có số D–I khác lượt trước → K = ngay.
    tu_dem (dict, tùy chọn) nhận {mã loại: [số H tự đếm | None, số I tự đếm | None]}. → số dòng đổi."""
    change = 0
    from_count = {} if from_count is None else from_count
    from_count_old = from_count_old or {}
    for i, (code, _) in enumerate(LAND_KIND):
        r, s = ROW_KIND + i, figures[code]
        old = [_number(ws.cell(r, c).value) for k, c in COLUMN_MACHINE.items() if k != 'tong'] + [_number(ws.cell(r, c).value) for c in MANUAL_COLUMN.values()]
        for k, c in COLUMN_MACHINE.items():
            if (code, k) != (CODE_OUTSIDE, 'tong'):
                ws.cell(r, c).value = int(s[k])
        from_count[code] = [None, None]
        for j, (k, c) in enumerate(MANUAL_COLUMN.items()):
            o = ws.cell(r, c)
            v, before = _manual_number(o.value), (from_count_old.get(code) or [None, None])[j]
            if k not in s:                                 # sổ bàn giao không đọc được: không đụng H, I, giữ số tự đếm lượt trước
                from_count[code][j] = before
                continue
            if v is None or (is_self_counted(o) and (before is None or v == before)):
                o.value = int(s[k])
                _background(o, FROM_TEMPLATE)
                from_count[code][j] = int(s[k])
            elif is_self_counted(o):
                _background(o, IMPORT_TEMPLATE)                          # gõ đè số tự đếm trong Excel: thành số nhập tay
        new = [int(s[k]) for k in COLUMN_MACHINE if k != 'tong'] + [_number(ws.cell(r, c).value) for c in MANUAL_COLUMN.values()]   # trống ≡ 0
        if old != new:
            _set_date(ws, r, date)
            change += 1
    return change


def _written_number(n):
    return f'{n:,}'.replace(',', '.')


def declaration_sentence(account, commune_level_name=''):
    """Câu ghi chú cách tính của bảng TỔNG HỢP từ thống kê của village_figures (thong_ke): {'thua' (thửa của danh sách phân loại), 'tinh'
    (cộng các thôn), 'chung' (thửa tính cho từ hai thôn), 'chua_gan' (thửa ở tờ chưa gán thôn), 'ngoai' (thửa trên hồ sơ đã thu chưa
    khớp danh sách), 'ly_do_chua_khop' ({mã lý do: số thửa} — câu nêu số của từng lý do có thửa)}. Chữ thôn theo cấp địa bàn
    (commune_level_name, #1677): phường → TDP, đặc khu → thôn / TDP, xã / chưa biết cấp → thôn như cũ."""
    t = config.village_owner(commune_level_name)
    sentence = [f'Tổng phân khai 2026-2027 là số thửa của danh sách phân loại (Bước 1) chia theo {t} dựa trên tờ bản đồ của {t} (Phân khai '
           f'2026 / 2027 nhập tay nếu chia theo năm, không cộng vào tổng). Danh sách có {_written_number(account["thua"])} thửa']
    if account['chung']:
        sentence.append(f'{_written_number(account["chung"])} thửa ở tờ chung của nhiều {t} tính cho mọi {t} có tờ đó nên cộng các {t} ra '
                   f'{_written_number(account["tinh"])} — dòng TỔNG CỘNG ghi số thửa không trùng: {_written_number(account["thua"] - account["chua_gan"])}')
    if account['chua_gan']:
        sentence.append(f'{_written_number(account["chua_gan"])} thửa ở tờ chưa gán {t} chưa tính cho {t} nào')
    sentence = '; '.join(sentence) + '.'
    if account.get('ngoai'):                          # người dùng 18/11/2026: "Ghi chú vào excel luôn" — số thật của từng lý do, mỗi lượt ghi lại
        reason = account.get('ly_do_chua_khop') or {}
        only_detail = ', '.join(f"{_written_number(reason[code])} thửa {f'trùng thửa của danh sách nhưng ở tờ của {t} khác (có thể là số tờ xã cũ)' if code == 'thon_khac' else owner}" for code, owner in MISMATCH_REASON_SENTENCE.items() if reason.get(code))
        sentence += (f' {_written_number(account["ngoai"])} thửa trên hồ sơ đã thu chưa khớp được với danh sách phân khai — không có nghĩa là nằm ngoài '
                f'phân khai{": " + only_detail if only_detail else ""}. Các thửa này tính riêng ở khối {OUTER_TITLE}, không tính vào Còn '
                f'phải làm (chi tiết ở sheet {NOTE_SHEET}).')
    return sentence


def _grand_total_row(ws):
    """Số dòng TỔNG CỘNG của sheet TỔNG HỢP (cột B); không thấy → None."""
    return next((r for r in range(ROW_VILLAGE, ws.max_row + 1)
                 if config.normalize_tdp(str(ws.cell(r, 2).value or '')) == config.normalize_tdp('TỔNG CỘNG')), None)


def _note_cell(ws):
    """Ô ghi chú của sheet TỔNG HỢP (cột A, cách dòng TỔNG CỘNG một dòng) nếu đang trống hoặc đang là ghi chú của chương trình — ô có
    chữ khác (người dùng tự gõ vào file) → None, không đụng."""
    r = _grand_total_row(ws)
    o = ws.cell(r + 2, 1) if r else None
    return o if o is not None and (o.value in (None, '') or str(o.value).startswith(NOTE_PREFIX)) else None


def update_frame(wb, notice_list=None, commune_level_name=''):
    """Đưa workbook về khung hiện hành — create_template gọi cho file mới, mỗi lượt chạy gọi cho file đang có (file tạo theo khung cũ được đổi
    tại đây; số nhập tay C, D của TỔNG HỢP và H, I của sheet thôn giữ nguyên; gọi lại nhiều lần không đổi gì thêm):
    - sheet thôn: dòng 13 thành dòng "Chưa khớp danh sách phân khai" (file cũ: dòng trống), dòng TỔNG CỘNG theo _village_total_formula
      (17/11/2026: C không còn = IF(tổng phân khai nhập tay > 0, …));
    - TỔNG HỢP: E = Tổng phải làm của thôn (trước 17/11/2026: = C + D nhập tay), F–M = phần trong danh sách phân khai, N = Còn lại
      phải làm của thôn, thêm khối O–T Chưa khớp danh sách phân khai (17/11/2026), ẩn hai cột trống H, I;
    - thong_ke (village_figures) → dòng TỔNG CỘNG của TỔNG HỢP ghi Tổng phân khai = số thửa KHÔNG TRÙNG của danh sách đã về ít nhất một
      thôn (thửa ở tờ chung tính cho nhiều thôn nên cộng cột sẽ lớn hơn — 18/11/2026), Còn phải làm của dòng đó = số ấy − đã bàn giao
      trong danh sách; ghi lại dòng "Ghi chú: …" dưới dòng TỔNG CỘNG."""
    ws_total = _sheet_total(wb)
    row, row_total = row_total_box(ws_total), _grand_total_row(ws_total)
    if ws_total.cell(3, 15).value in (None, ''):                      # tiêu đề khối O–T: dựng một lần (ô đã gộp không định dạng lại được)
        for region, owner in (('O3:T3', OUTER_TITLE), ('O4:P4', 'Đã cấp GCN'), ('Q4:R4', 'Đơn đăng ký'), ('S4:T4', 'Đã bàn giao \nVPĐK'),
                          ('O5', 'Thu thập (GCN, CCCD)'), ('P5', 'Hoàn thiện (Biểu 01)'), ('Q5', 'Thu thập Đơn đăng ký'),
                          ('R5', 'Hoàn thiện Đơn đăng ký'), ('S5', 'Đã cấp GCN'), ('T5', 'Đơn đăng ký')):
            _header(ws_total, region, owner)
        for c, w in zip('OPQRST', (9.4, 10.4, 10.1, 10.4, 12.1, 12.6)):
            ws_total.column_dimensions[c].width = w
    ws_total['F3'].value, ws_total['O3'].value = INNER_TITLE, OUTER_TITLE    # O3: file lên khung trước 18/11/2026 mang tên cũ
    for c in 'HI':
        ws_total.column_dimensions[c].hidden = True
    for k, name in match_tdp_sheet(wb.sheetnames)[0].items():
        ws = wb[name]
        if ws.cell(ROW_OUTSIDE, 2).value in (None, ''):
            _row_kind(ws, ROW_OUTSIDE - ROW_KIND)
        ws.cell(ROW_OUTSIDE, 2).value = LAND_KIND[-1][1]
        _village_total_formula(ws)
        r = row.get(k)
        if r is None:
            continue
        cell_village = _reference(name, '')[1:]                            # 'tên sheet'!
        ws_total.cell(r, 5).value = f'={cell_village}C{ROW_TOTAL}'
        ws_total.cell(r, SOURCE_COLUMN_COUNT).value = f'={cell_village}J{ROW_TOTAL}'
        for c, column in VILLAGE_CELL_IN_TOTAL.items():
            ws_total.cell(r, c).value = f'={cell_village}{column}{ROW_TOTAL}-{cell_village}{column}{ROW_OUTSIDE}'
        for c, column in OUTSIDE_CELL_IN_TOTAL.items():
            _cell(ws_total, (r, c), f'={cell_village}{column}{ROW_OUTSIDE}', number_format=DD_NUMBER)
    if row_total:
        for c in OUTSIDE_CELL_IN_TOTAL:
            column = get_column_letter(c)
            _cell(ws_total, (row_total, c), f'=SUM({column}{ROW_VILLAGE}:{column}{row_total - 1})', bold=True, number_format=DD_NUMBER)
        # Dòng TỔNG CỘNG không cộng trùng thửa ở tờ chung (18/11/2026): Tổng phân khai = số thửa của danh sách đã về ít nhất một thôn
        # (số của lượt chạy, không phải công thức); Còn phải làm = số đó − đã bàn giao trong danh sách (L, M mỗi thửa chỉ một thôn)
        if notice_list:
            ws_total.cell(row_total, 5).value = notice_list['thua'] - notice_list['chua_gan']
        ws_total.cell(row_total, SOURCE_COLUMN_COUNT).value = f'=E{row_total}-L{row_total}-M{row_total}'
    o = _note_cell(ws_total) if notice_list else None
    if o is not None:
        region = f'A{o.row}:{get_column_letter(SOURCE_COLUMN_COUNT)}{o.row}'
        if region not in {str(v) for v in ws_total.merged_cells.ranges}:
            ws_total.merge_cells(region)
        _cell(ws_total, (o.row, 1), f'{NOTE_PREFIX} {declaration_sentence(notice_list, commune_level_name)}', align='left', valign='top', wrap=True, border=False)
        ws_total.row_dimensions[o.row].height = 90


def fill_auto_sign(wb, date):
    """Kỳ theo dõi chưa ai nhập tay (ô A2 của TỔNG HỢP trống, hoặc còn là chữ lượt trước tự ghi) → "đến dd/mm/yyyy" theo ngày của lượt
    chạy; chữ người dùng nhập giữ nguyên."""
    sign = str(_sheet_total(wb)['A2'].value or '').removeprefix(SIGN_PREFIX).strip()
    if not sign or AUTO_SIGN_TEMPLATE.fullmatch(sign):
        write_sign(wb, f'đến {date:%d/%m/%Y}')


def fill_report(wb, date, figures, from_count_old=None, notice_list=None, commune_level_name=''):
    """Điền số hôm nay cho các sheet trong so_lieu (kết quả current_figures()['tdp']); số nhập tay không đụng (H, I tự đếm theo
    fill_village_sheet; tu_dem_cu = "tu_dem" của bao_cao_ngay.json lượt trước {tên sheet: {mã loại: [H, I]}}); sheet TỔNG HỢP: khung và
    dòng ghi chú theo update_frame (thong_ke = current_figures()['phan_khai']), kỳ theo dõi chưa nhập tay thì fill_auto_sign.
    → {'ngay', 'tdp': {tên sheet: {'tdp', 'thua', 'ho_so', 'loai', 'doi'}}, 'tu_dem': {tên sheet: {mã loại: [H, I]}}, 'canh_bao'}."""
    result = {'ngay': date.isoformat(), 'tdp': {}, 'tu_dem': {}, 'canh_bao': []}
    for name, s in figures.items():
        result['tu_dem'][name] = {}
        result['tdp'][name] = {**s, 'doi': fill_village_sheet(wb[name], date, s['loai'], (from_count_old or {}).get(name), result['tu_dem'][name])}
    update_frame(wb, notice_list, commune_level_name)
    fill_auto_sign(wb, date)
    wb.calculation.fullCalcOnLoad = True        # openpyxl không tính công thức: Excel tính lại khi mở
    return result


# ---------------------------------------------------------------- hai sheet tờ bản đồ thôn cũ / quy đổi tờ (17/11/2026)
def old_village_group(village, sheet_village, old_village, conversion):
    """Dòng của sheet TỜ BẢN ĐỒ THÔN CŨ: mỗi thôn của `thon` một NHÓM, mỗi thôn cũ gộp vào một dòng [thôn, tờ hiện hành của thôn, thôn
    cũ, xã cũ, tờ của thôn cũ theo số của xã cũ, tờ hiện hành tương ứng]. sheet_village = config.read_sheet_villages, old_village = config.read_old_villages,
    quy_doi = config.convert_sheet. Xã cũ của thôn cũ theo tien_do.old_commune_for_old_hamlet (như cột Tờ 3 cấp của trang Tiến độ); tờ hiện hành
    tương ứng = tờ của thôn cũ + số cộng của xã cũ đó. Thôn chưa khai tờ / chưa khai thôn cũ → PENDING_DECLARE ở cột ấy."""
    TD = _progress()
    sheet_of = {config.normalize_tdp(t): items for t, items in sheet_village.items()}
    old_of = {config.normalize_tdp(t): old for t, old in old_village.items()}
    out = []
    for t in village:
        to2 = sheet_of.get(config.normalize_tdp(t)) or []
        group = []
        for name, items in (old_of.get(config.normalize_tdp(t)) or {PENDING_DECLARE: []}).items():
            commune = TD.old_commune_for_old_hamlet(items, to2, conversion)
            new = [str(int(x) + commune['cong']) for x in items if str(x).isdigit() and commune['to_tu'] <= int(x) <= commune['to_den']] if commune else []
            group.append([t, config.sheet_range_string(to2) or PENDING_DECLARE, name, commune['ten'] if commune else '', config.sheet_range_string(items),
                         config.sheet_range_string(new)])
        out.append(group)
    return out


def conversion_group(conversion):
    """Dòng của sheet QUY ĐỔI TỜ BẢN ĐỒ từ bảng quy đổi của địa bàn (config.convert_sheet — kiểu "xa_cu": mỗi xã cũ một khoảng; kiểu
    "mac_dinh": các khoảng chung cho cả địa bàn): [xã cũ, tờ theo xã cũ, cộng thêm, tờ hiện hành, tờ đã đánh lại số thửa]. Chưa có bảng
    → một dòng PENDING_DECLARE."""
    def range(a, b):
        return str(a) if a == b else f'{a}-{b}'
    conversion = conversion or {}
    item = [(x.get('ten') or '', x) for x in conversion.get('xa_cu') or []] or [('(cả địa bàn)', x) for x in conversion.get('mac_dinh') or []]
    return [[[name, range(x['to_tu'], x['to_den']), x['cong'], range(x['to_tu'] + x['cong'], x['to_den'] + x['cong']),
              config.sheet_range_string([str(t) for t in x.get('to_doi_thua') or []])]] for name, x in item] or [[[PENDING_DECLARE, '', '', '', '']]]


def _sheet_aux(wb, name, title, owner_note, column, group, column_count_merge=0):
    """Dựng lại sheet `ten` ở cuối file (sheet cũ cùng tên bị xóa): A1 tiêu đề, A2 chú thích, dòng ROW_COLUMN_AUX tên cột — cot = [(tên,
    độ rộng)], thêm cột STT ở đầu — rồi các NHÓM dòng của `nhom`; mỗi nhóm một STT, STT và so_cot_gop cột đầu gộp ô dọc cả nhóm."""
    if name in wb.sheetnames:
        del wb[name]
    ws = wb.create_sheet(name)
    column = [('STT', 5), *column]
    for r, owner, bold in ((1, title, True), (2, owner_note, False)):
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=len(column))
        _cell(ws, (r, 1), owner, bold=bold, align='left', wrap=True, border=False)
    ws.row_dimensions[2].height = 33
    for c, (owner, width) in enumerate(column, 1):
        _cell(ws, (ROW_COLUMN_AUX, c), owner, bold=True, background=HEADER_TEMPLATE, align='center', wrap=True)
        ws.column_dimensions[get_column_letter(c)].width = width
    r = ROW_COLUMN_AUX + 1
    for i, row in enumerate(group, 1):
        for j, d in enumerate(row):
            for c, v in enumerate((i, *d), 1):
                _cell(ws, (r + j, c), v if j == 0 or c > column_count_merge + 1 else None, align='center' if c == 1 else 'left', wrap=True,
                   text=True)
        if len(row) > 1:
            for c in range(1, column_count_merge + 2):
                ws.merge_cells(start_row=r, start_column=c, end_row=r + len(row) - 1, end_column=c)
        r += len(row)
    ws.freeze_panes = ws.cell(ROW_COLUMN_AUX + 1, 1)
    _print_page(ws)


def use_locality_sheet(wb, village, sheet_village, old_village, conversion):
    """Dựng lại hai sheet cuối file từ cấu hình địa bàn (mỗi lượt ghi báo cáo): SHEET_OLD_VILLAGE (old_village_group) và CONVERSION_SHEET
    (conversion_group). Các sheet khác không đụng."""
    has_old = any(old_village.values())
    _sheet_aux(wb, SHEET_OLD_VILLAGE, 'TỜ BẢN ĐỒ CỦA THÔN VÀ THÔN CŨ GỘP VÀO',
               'Tờ hiện hành: số tờ bản đồ địa chính đang dùng (2 cấp) — Tổng phân khai của thôn đếm thửa theo các tờ này. Tờ của thôn cũ: '
               'số tờ theo xã cũ, trước quy đổi (3 cấp); bảng quy đổi ở sheet ' + CONVERSION_SHEET + '.'
               + ('' if has_old else ' Địa bàn chưa khai thôn cũ gộp vào thôn.'),
               [('Thôn / TDP', 16), ('Tờ hiện hành của thôn (2 cấp)', 42), ('Thôn cũ gộp vào', 22), ('Xã cũ', 12),
                ('Tờ của thôn cũ (số tờ xã cũ, 3 cấp)', 36), ('Tờ hiện hành tương ứng (sau quy đổi)', 36)],
               old_village_group(village, sheet_village, old_village, conversion), column_count_merge=2)
    village_commune = (conversion or {}).get('thon_xa_cu') or {}
    _sheet_aux(wb, CONVERSION_SHEET, 'BẢNG QUY ĐỔI TỜ BẢN ĐỒ: TỜ THEO XÃ CŨ (3 CẤP) → TỜ HIỆN HÀNH (2 CẤP)',
               'Tờ hiện hành = tờ theo xã cũ + số cộng thêm; tờ ngoài khoảng của xã cũ giữ nguyên số.'
               + (' Xã cũ mặc định của thôn: ' + ', '.join(f'{t} → {x}' for t, x in village_commune.items()) + '.' if village_commune else ''),
               [('Xã cũ', 18), ('Tờ theo xã cũ (3 cấp)', 20), ('Cộng thêm', 12), ('Tờ hiện hành (2 cấp)', 20),
                ('Tờ đã đánh lại số thửa (số hiện hành)', 40)], conversion_group(conversion))
    wb.active = 0


def note_group(account, set_result=(), commune_level_name=''):
    """Dòng của sheet LƯU Ý từ thống kê của village_figures (thong_ke) và các thôn bị bỏ qua: mỗi lưu ý một NHÓM [lưu ý, số thửa, giải
    thích]; lưu ý tờ chưa gán thôn kèm mỗi tờ một dòng ["Tờ N", số thửa, '']; lưu ý thửa chưa khớp danh sách kèm mỗi lý do có thửa một
    dòng (MISMATCH_REASON). Chữ thôn theo cấp địa bàn (#1677): phường → TDP, đặc khu → thôn / TDP, xã / chưa biết cấp → thôn như cũ
    (tên chế độ "Tách theo thôn" giữ nguyên). Không có gì → một dòng "Không có lưu ý"."""
    t = config.village_owner(commune_level_name)
    out = []
    if account.get('chua_gan'):
        to = account.get('to_chua_gan') or {}
        out.append([[f'Thửa ở tờ chưa gán {t}', account['chua_gan'],
                     f'Tờ {config.sheet_range_string(list(to))} chưa gán cho {t} nào nên thửa ở các tờ này không tính vào Tổng phân khai của {t} '
                     f'nào và không nằm trong dòng TỔNG CỘNG. Cách xử lý: {config.declared_locality_sentence("to", commune_level_name)} rồi cập nhật lại báo cáo.'],
                    *[[f'Tờ {to_so}', n, ''] for to_so, n in to.items()]])
    if account.get('chung'):
        out.append([[f'Thửa ở tờ chung của nhiều {t}', account['chung'],
                     f'Tính cho mọi {t} có tờ đó (như Bước 1 chế độ Tách theo thôn): cộng Tổng phân khai các {t} ra '
                     f'{_written_number(account["tinh"])}, dòng TỔNG CỘNG ghi số thửa không trùng {_written_number(account["thua"] - account["chua_gan"])}.']])
    if account.get('ngoai'):
        reason = account.get('ly_do_chua_khop') or {}
        out.append([['Thửa trên hồ sơ chưa khớp danh sách phân khai', account['ngoai'],
                     f'Hồ sơ đã thu nhưng thửa chưa khớp được với danh sách phân loại Bước 1 — chưa chắc nằm ngoài phân khai, xem ba lý do '
                     f'bên dưới. Tính riêng ở dòng / khối {OUTER_TITLE}, không tính vào Còn phải làm.'],
                    *[[receive.format(thon=t), reason[code], explain_note.format(thon=t)]
                      for code, (receive, explain_note) in MISMATCH_REASON.items() if reason.get(code)]])
    if account.get('don_quy_doi'):
        out.append([['Thửa trên đơn ghi số tờ theo xã cũ — đã quy đổi', account['don_quy_doi'],
                     f'Ô tờ của đơn (cột T) ghi số tờ theo bản đồ xã cũ; quy đổi theo bảng quy đổi tờ của địa bàn ra đúng một thửa của '
                     f'danh sách phân loại thuộc {t} đã thu đơn nên đã tính là khớp. Nên sửa ô T, U ở trang Rà soát OCR về số tờ / thửa '
                     f'hiện hành.']])
    if account.get('khong_thon'):
        out.append([[f'Thửa trên hồ sơ không xác định được {t}', account['khong_thon'],
                     f'Tờ chưa gán {t} và phiên OCR không mang tên {t}: không tính vào báo cáo.']])
    if set_result:
        out.append([[f'{config.first_village_owner(commune_level_name)} chưa có số liệu', '',
                     ', '.join(set_result) + f' — chưa có thửa của danh sách phân loại lẫn hồ sơ đã thu: sheet của {t} giữ nguyên.']])
    return out or [[['Không có lưu ý', '', '']]]


def use_note_sheet(wb, date, notice_list, set_result=(), commune_level_name=''):
    """Dựng lại sheet LƯU Ý (cuối file) của lượt chạy ngày `ngay` — note_group; các sheet khác không đụng."""
    _sheet_aux(wb, NOTE_SHEET, 'LƯU Ý KHI ĐỌC BÁO CÁO',
               f'Ghi lại mỗi lượt cập nhật — lượt gần nhất: {date:%d/%m/%Y}. Dòng "Tờ …" dưới một lưu ý là số thửa của từng tờ.',
               [('Lưu ý', 40), ('Số thửa', 12), ('Giải thích', 110)], note_group(notice_list, set_result, commune_level_name))
    wb.active = 0


def write_manual_entry(wb, village, part_declare, handover, date):
    """Số nhập tay của một thôn: phan_khai (2026, 2027) → TỔNG HỢP C, D; ban_giao {mã loại: (đã cấp GCN, đơn đăng ký)} → sheet thôn H, I:
    số → số nhập tay (nền IMPORT_TEMPLATE); None → không nhập tay: ô đang tự đếm (nền FROM_TEMPLATE) giữ nguyên, ô đang có số tay thì xóa (lượt chạy
    sau tự đếm từ sổ bàn giao). Dòng có số bàn giao đổi → K = ngay. Thôn không có trong file → ValueError."""
    match_value, _ = match_tdp_sheet(wb.sheetnames)
    ws_total = _sheet_total(wb)
    r = row_total_box(ws_total).get(tdp_key(village))
    if r is None or tdp_key(village) not in match_value:
        raise ValueError(f'thôn "{village}" không có trong file báo cáo')
    for c, v in zip(DECLARATION_COLUMN, part_declare):
        ws_total.cell(r, c).value = v
    ws = wb[match_value[tdp_key(village)]]
    for i, (code, _) in enumerate(LAND_KIND):
        if code not in handover:
            continue
        row = ROW_KIND + i
        old = [_manual_number(ws.cell(row, c).value) for c in MANUAL_COLUMN.values()]
        for c, v in zip(MANUAL_COLUMN.values(), handover[code]):
            o = ws.cell(row, c)
            if v is not None:
                o.value = v
                _background(o, IMPORT_TEMPLATE)
            elif not is_self_counted(o):
                o.value = None
        if old != [_manual_number(ws.cell(row, c).value) for c in MANUAL_COLUMN.values()]:
            _set_date(ws, row, date)
    wb.calculation.fullCalcOnLoad = True


def write_sign(wb, sign):
    """Ô A2 của TỔNG HỢP: "Kỳ theo dõi: <ky>" (sheet thôn tham chiếu ô này)."""
    _sheet_total(wb)['A2'].value = f'{SIGN_PREFIX} {" ".join(str(sign or "").split())}'.rstrip()
    wb.calculation.fullCalcOnLoad = True


def _open_report(source, **kw):
    """openpyxl.load_workbook file báo cáo ngày. File 0 byte / hỏng → ValueError câu tiếng Việt (openpyxl ném zipfile.BadZipFile — không
    phải OSError / ValueError, lọt qua mọi chỗ bắt lỗi của trang và lượt lịch, làm vỡ trang Báo cáo ngày; 10/11/2026)."""
    try:
        return openpyxl.load_workbook(source, **kw)
    except zipfile.BadZipFile as e:
        raise ValueError(f'file báo cáo {config.DAILY_REPORT_FILE} hỏng hoặc rỗng (không phải file Excel đọc được) — đóng Excel nếu '
                         'đang mở, hoặc đổi tên / xóa file để chương trình tạo lại theo mẫu') from e


def _read_sheet_aux(ws):
    """Một sheet dựng bằng _sheet_aux → {'ten' (tên sheet), 'tieu_de', 'chu_thich', 'cot': [tên cột, bỏ STT], 'dong': [[chữ từng ô]]};
    ô gộp dọc lấy giá trị ô đầu vùng gộp, dòng trống bỏ."""
    root = {(r, c): (v.min_row, v.min_col) for v in ws.merged_cells.ranges if v.min_row > ROW_COLUMN_AUX
           for r in range(v.min_row, v.max_row + 1) for c in range(v.min_col, v.max_col + 1)}
    column = [str(c.value) for c in ws[ROW_COLUMN_AUX][1:] if c.value not in (None, '')]
    row = []
    for r in range(ROW_COLUMN_AUX + 1, ws.max_row + 1):
        d = [ws.cell(*root.get((r, c), (r, c))).value for c in range(2, len(column) + 2)]
        if any(v not in (None, '') for v in d):
            row.append(['' if v is None else str(v) for v in d])
    return {'ten': ws.title, 'tieu_de': str(ws['A1'].value or ''), 'chu_thich': str(ws['A2'].value or ''), 'cot': column, 'dong': row}


def read_content(nd):
    """Nội dung file báo cáo cho trang (openpyxl không tính công thức nên trang tự cộng): {'ky', 'ghi_chu' (dòng ghi chú cách tính Tổng
    phân khai dưới bảng TỔNG HỢP, bỏ chữ "Ghi chú:"; chưa có → ''), 'tong_phan_khai' (ô Tổng phân khai của dòng TỔNG CỘNG khi là số —
    số thửa không trùng của lượt chạy gần nhất; còn là công thức / trống → None, trang tự cộng các thôn), 'thon': [{'thon', 'phan_khai': (2026, 2027) — None khi chưa nhập,
    'dong': [{'ma', 'nhan', 'tong', 'thu_gcn', 'hoan_gcn', 'thu_don', 'hoan_don', 'giao_gcn', 'giao_don' (None khi trống), 'ngay' (date
    | None), 'giao_tu' [H, I là số tự đếm từ sổ bàn giao — nền FROM_TEMPLATE]}]}] theo thứ tự sheet, 'bang_phu': [_read_sheet_aux của sheet tờ
    bản đồ thôn cũ, quy đổi tờ — sheet nào file chưa có thì không có mục]}. nd: bytes của file."""
    wb = _open_report(io.BytesIO(nd))
    ws_total = _sheet_total(wb)
    sign = str(ws_total['A2'].value or '')
    sign = sign[len(SIGN_PREFIX):].strip() if sign.startswith(SIGN_PREFIX) else sign.strip()
    row_of = row_total_box(ws_total)
    o_gc, row_total = _note_cell(ws_total), _grand_total_row(ws_total)
    out = {'ky': sign, 'ghi_chu': str(o_gc.value or '')[len(NOTE_PREFIX):].strip() if o_gc is not None else '', 'thon': [],
           'tong_phan_khai': _manual_number(ws_total.cell(row_total, 5).value) if row_total else None,
           'bang_phu': [_read_sheet_aux(wb[s]) for s in SHEET_AUX if s in wb.sheetnames]}
    for k, name in match_tdp_sheet(wb.sheetnames)[0].items():
        ws, r = wb[name], row_of.get(k)
        pk = tuple(_manual_number(ws_total.cell(r, c).value) for c in DECLARATION_COLUMN) if r else (None, None)
        row = []
        for i, (code, receive) in enumerate(LAND_KIND):
            d = ROW_KIND + i
            row.append({'ma': code, 'nhan': receive, **{k2: _number(ws.cell(d, c).value) for k2, c in COLUMN_MACHINE.items()},
                         **{k2: _manual_number(ws.cell(d, c).value) for k2, c in MANUAL_COLUMN.items()}, 'ngay': _date(ws.cell(d, COLUMN_DATE).value),
                         'giao_tu': [is_self_counted(ws.cell(d, c)) and ws.cell(d, c).value is not None for c in MANUAL_COLUMN.values()]})
        out['thon'].append({'thon': name, 'phan_khai': pk, 'dong': row})
    return out


# ---------------------------------------------------------------- nguồn số liệu (chế độ máy)
class MachineSource:
    """Dữ liệu trong data/<địa bàn>/ trên máy."""

    def __init__(self, locality, root=None):
        self.locality = locality
        self.d = config.paths(root or config.DATA_ROOT, locality, root_template=config.TEMPLATE_ROOT)
        self.file = self.d['DAILY_REPORT_PATH']

    def describe(self):
        return f'data/{self.locality}/bao_cao_ngay/{config.DAILY_REPORT_FILE}'

    def name(self):
        return config.accented_name(self.locality)[1]

    def commune_level_name(self):
        """'Xã' / 'Phường' / 'Đặc khu' / '' của địa bàn (config.commune_level_name) — chữ thôn/TDP của mẫu + câu ghi chú (#1677);
        nguồn CSDL trên máy chủ có hàm cùng tên."""
        return config.commune_level_name(self.locality)

    def list_village(self):
        """Thôn / TDP của thon.json; chưa khai thì tên các sheet của file báo cáo đã có."""
        village = config.read_villages(self.d['VILLAGE_PATH'])
        if not village and self.has_report():
            wb = _open_report(self.file, read_only=True)
            try:
                village = list(match_tdp_sheet(wb.sheetnames)[0].values())
            finally:
                wb.close()
        return village

    def sheet_village(self):
        return config.read_sheet_villages(self.d['VILLAGE_PATH'])

    def old_village(self):
        """{thôn: {thôn cũ: [tờ theo số của xã cũ]}} của thon.json."""
        return config.read_old_villages(self.d['VILLAGE_PATH'])

    def convert_sheet(self):
        """Bảng quy đổi tờ của địa bàn (config.convert_sheet); không có → None."""
        return config.convert_sheet(self.locality, self.d['LOCALITY_PATH'])

    def session_step1(self):
        """[(tên TDP / thôn của phiên, mã phiên, mốc, file PHAN_LOAI_DAT)] — phiên Bước 1 mới nhất (theo lúc chạy) của từng TDP."""
        out, d = {}, self.d['BATCH_DIR']
        if not d.exists():
            return []
        for p in sorted(d.iterdir()):
            if not p.is_dir():
                continue
            td = config.batch_folder(p.name, d)
            f = td['CLASSIFICATION'] / config.CLASSIFICATION_FILE
            if not f.exists():
                continue
            try:
                log = json.loads((td['CLASSIFICATION'] / 'phan_loai.json').read_text(encoding='utf-8'))
            except (OSError, ValueError):
                log = {}
            tdp = str(log.get('tdp') or '')
            if not tdp:
                files = log.get('doc_file') or []
                tdp = config.tdp_from_filename(files[0].get('file', '')) if files else ''
            marker = str(log.get('thoi_gian') or datetime.fromtimestamp(f.stat().st_mtime).isoformat())
            k = tdp_key(tdp) or p.name
            if k not in out or marker > out[k][2]:
                out[k] = (tdp, p.name, marker, f)
        return list(out.values())

    def parcel_step1(self, journal):
        """[(tên TDP / thôn của phiên Bước 1, {Mã tờ-thửa: …} như tien_do.classification_counts parcels=)] — mỗi TDP phiên mới nhất (session_step1),
        nhat_ky = read_journal() phủ lên hai ô chủ; file không đọc được thì bỏ phiên đó."""
        TD, out = _progress(), []
        for tdp, _, _, f in self.session_step1():
            parcel = {}
            if TD.classification_counts(f, journal, parcel) is not None:
                out.append((tdp, parcel))
        return out

    def read_journal(self):
        """Quy chủ trên bản đồ (05/11/2026): giá trị mới nhất theo thửa trong ban_do/nhat_ky_quy_chu.xlsx; file hỏng → ValueError."""
        import quy_chu
        return quy_chu.latest(quy_chu.read_journal(self.d['MAP_JOURNAL']))

    def dossier_review(self):
        """Thửa trên hồ sơ đã thu, theo bảng rà soát của mọi phiên OCR (dot/<mã>/ra_soat.xlsx, sheet Rà soát) → [{'don' (dòng đơn ĐKĐĐ —
        ocr/don_dkdd.is_ddk_row), 'ma' (Mã tờ-thửa BĐĐC: GCN theo V/W, đơn theo T/U — cùng quy tắc Bước 5 ghi sổ; thiếu → ''), 'to' (tờ
        BĐĐC), 'thon' (đơn vị của phiên), 'loai' (mã loại đất 1), 'kiem' (mọi dòng đã "Đã kiểm"), 'ho_so' (mã hồ sơ — đối chiếu sổ bàn
        giao)}]. Mỗi (mã hồ sơ, tờ, thửa ghi trên giấy)
        một mục — một GCN nhiều người là nhiều dòng cùng thửa, hồ sơ không đọc được tờ / thửa tính một mục; cùng hồ sơ ở hai phiên tính
        một lần (đã kiểm xong ở một phiên là đủ). Dòng "Loại bỏ" không tính. Bảng không đọc được / thiếu cột → bỏ qua bảng đó."""
        return merge_dossiers(self._row_review())

    def _row_review(self):
        """Dòng của sheet Rà soát của mọi phiên OCR, theo tên phiên rồi thứ tự dòng → (mã phiên, thôn của phiên, {cột của COLUMN_DOSSIER: chữ})."""
        TD = _progress()
        d = self.d['BATCH_DIR']
        for p in sorted(d.iterdir()) if d.exists() else []:
            try:
                td = config.batch_folder(p.name, d)
            except ValueError:
                continue
            if not p.is_dir() or not td['REVIEW'].is_file():
                continue
            try:
                wb = openpyxl.load_workbook(td['REVIEW'], read_only=True, data_only=True)
            except TD.XLSX_ERRORS:
                continue
            village = TD._session_unit(p.name, TD._json(td['SUMMARY']), TD._json(td['MANIFEST']))
            try:
                if TD.REVIEW_SHEET not in wb.sheetnames:
                    continue
                rows = wb[TD.REVIEW_SHEET].iter_rows(values_only=True)
                hdr = [config.nfc(str(h)) if h is not None else '' for h in next(rows, ())]
                vt = {k: next((i for i, h in enumerate(hdr) if h == name or h.startswith(name + ' · ')), None)
                      for k, name in (('ma', 'Mã hồ sơ'), ('tt', TD.STATUS_COLUMN), *((c, c) for c in COLUMN_DOSSIER[2:]))}
                if vt['tt'] is None:
                    continue
                for r in rows:
                    if all(v in (None, '') for v in r):
                        continue
                    yield p.name, village, {k: r[j] for k, j in vt.items() if j is not None and j < len(r)}
            finally:
                wb.close()

    def handover_count(self):
        """Khóa mã hồ sơ (config.dossier_code_key) có trong sổ bàn giao của địa bàn (ban_giao.py, 14/11/2026); chưa có sổ (địa bàn chưa
        đánh dấu bàn giao lần nào) → None: H, I không tự đếm, như trước khi có sổ. Sổ hỏng → ValueError (câu của ban_giao.read_entries)."""
        import ban_giao
        p = ban_giao.ledger_path(self.d)
        return set(ban_giao.latest_by_record(ban_giao.read_entries(p))) if p.exists() else None

    def has_report(self):
        return self.file.exists()

    def read_report(self):
        return self.file.read_bytes()

    def create_report(self, village):
        """Dựng file báo cáo trắng theo mẫu (create_template) cho `thon`, kèm hai sheet tờ bản đồ thôn cũ / quy đổi tờ. → danh sách thôn."""
        wb = create_template(self.name(), village, self.commune_level_name())
        use_locality_sheet(wb, village, self.sheet_village(), self.old_village(), self.convert_sheet())
        self.file.parent.mkdir(parents=True, exist_ok=True)
        self.save(wb)
        return village

    def edit(self, function):
        """Mở file báo cáo, gọi ham(workbook) rồi ghi lại (số nhập tay từ trang)."""
        wb = _open_report(io.BytesIO(self.read_report()))
        function(wb)
        self.save(wb)

    def save(self, wb):
        """Ghi workbook vào file báo cáo (qua file tạm; file đang mở trong Excel → PermissionError). → bytes đã ghi."""
        buf = io.BytesIO()
        wb.save(buf)
        self._write(self.file, buf.getvalue())
        return buf.getvalue()

    @staticmethod
    def _write(f, nd):
        # Tên tạm theo tiến trình: lượt lịch (--lich) và nút Cập nhật hôm nay chạy cùng lúc thì mỗi bên đổi tên file tạm của mình —
        # trước 29/10/2026 tên chung, bên sau FileNotFoundError, trang báo 'có lỗi (mã 1)' dù file đã ghi (rà soát T4-107)
        temp = f.with_name(f'{f.stem}.{os.getpid()}.tmp')
        temp.write_bytes(nd)
        try:
            os.replace(temp, f)                  # file đang mở trong Excel → PermissionError
        except PermissionError:
            temp.unlink(missing_ok=True)
            raise

    def write_summary(self, summary):
        self._write(self.file.parent / SUMMARY_NAME, json.dumps(summary, ensure_ascii=False, indent=1).encode('utf-8'))

    def read_summary(self):
        """Tóm tắt lần cập nhật gần nhất; None khi chưa có file hoặc file của mẫu cũ (phien_ban khác). File có mà không đọc được (cụt,
        hỏng) → ValueError để trang báo đúng nguyên nhân, không coi là "chưa cập nhật lần nào" (rà soát T2-207)."""
        f = self.file.parent / SUMMARY_NAME
        if not f.exists():
            return None
        try:
            status = json.loads(f.read_text(encoding='utf-8'))
        except (OSError, ValueError) as e:
            raise ValueError(f'không đọc được {SUMMARY_NAME} ({type(e).__name__}: {e})') from e
        return status if isinstance(status, dict) and status.get('phien_ban') == VERSION else None


# ---------------------------------------------------------------- tính và điền
COLUMN_DOSSIER = ('ma', 'tt', 'C', 'T', 'U', 'V', 'W', 'Z')      # của một dòng rà soát: Mã hồ sơ, Trạng thái rà soát, rồi các cột báo cáo


def merge_dossiers(rows):
    """Phần gộp của MachineSource.dossier_review từ dòng rà soát ĐÃ ĐỌC — cac_dong = [(mã phiên, thôn của phiên, {cột của COLUMN_DOSSIER: giá trị
    ô (thiếu / None = trống)})] theo thứ tự phiên rồi thứ tự dòng của bảng. Máy chủ trung tâm gộp bảng ra_soat_dong bằng chính hàm này
    (trung_tam/routers/tien_do_bao_cao_ngay.py)."""
    from ocr import don_dkdd                    # nạp ở đây: kéo theo pypdf, lệnh --cai-lich / --go-lich không cần
    TD = _progress()
    out = {}
    for session, village, r in rows:
        def o(k):
            return '' if r.get(k) is None else config.nfc(str(r[k])).strip()
        if o('tt') == TD.EXCLUDED:
            continue
        form = don_dkdd.is_ddk_row({'C': o('C'), '_ma_ho_so': o('ma')})
        t, u = config.normalize_sheet(o('T')), config.normalize_sheet(o('U'))
        to, parcel = (t, u) if form else (config.normalize_sheet(o('V')), config.normalize_sheet(o('W')))
        m = out.setdefault((session, form, o('ma'), t or to, u or parcel),
                           {'don': form, 'ma': '', 'to': '', 'thon': village, 'loai': '', 'kiem': True, 'ho_so': o('ma')})
        m['ma'] = m['ma'] or (f'{to}_{parcel}' if to and parcel else '')
        m['to'], m['loai'] = m['to'] or to, m['loai'] or o('Z')
        m['kiem'] = m['kiem'] and o('tt') == TD.CHECKED
    merge = {}
    for (_, *k), m in out.items():
        g = merge.setdefault(tuple(k), m)
        if g is not m:
            g['kiem'] = g['kiem'] or m['kiem']
            for c in ('ma', 'to', 'loai'):
                g[c] = g[c] or m[c]
    return list(merge.values())


def _sheet_of(code):
    return config.normalize_sheet(code.split('_', 1)[0]) if '_' in code else config.normalize_sheet(code)


def kind_of(b):
    """Mã loại đất (LOAI_DAT) của một thửa Bước 1 (tien_do.classification_counts parcels=): Đất ở / Đất nông nghiệp theo sheet có chủ / chưa có chủ;
    Đất UBND + Đất khác gộp, đã có tên chủ → 'khac_co', chưa → 'khac_khong' (người dùng chốt 12/11/2026)."""
    if b.get('nhom') == 'Đất ở':
        return 'o_khong' if b['can'] else 'o_co'
    if b.get('nhom') == 'Đất nông nghiệp':
        return 'nn_khong' if b['can'] else 'nn_co'
    return 'khac_co' if b['quy'] else 'khac_khong'


def conversion_range(table):
    """Bảng quy đổi tờ của địa bàn (config.convert_sheet) → [(tờ từ, tờ đến, số cộng)] các khoảng có cộng thêm (khoảng cộng 0 là tờ đã
    đúng số hiện hành, đã so thẳng); không có bảng → []."""
    out = []
    for m in [*((table or {}).get('mac_dinh') or []), *((table or {}).get('xa_cu') or [])]:
        try:
            start, end, offset = int(m['to_tu']), int(m['to_den']), int(m.get('cong') or 0)
        except (KeyError, TypeError, ValueError):
            continue
        if offset:
            out.append((start, end, offset))
    return out


def converted_form_sheet(code, ranges, parcels, village_key):
    """Mã tờ-thửa của danh sách mà thửa `ma` trên ĐƠN ứng với khi số tờ trên đơn là số tờ xã cũ (20/11/2026 — người dùng: "sao đơn dkdd
    khớp nhiều mà nó lại không nằm trong danh sách phân khai"; đơn Chợ Sa ghi tờ theo bản đồ Đan Hội cũ: tờ 60 thửa 31 của Vũ Trí Hữu là
    thửa 236_31 của danh sách): thử mọi khoảng của bảng quy đổi tờ chứa số tờ đó, chỉ nhận khi ra ĐÚNG MỘT thửa của danh sách thuộc thôn
    `k` (khóa normalize_tdp của thôn đã thu đơn) — không có / nhiều ứng viên → None (giữ lý do chưa khớp như cũ)."""
    sheet, _, parcel = (code or '').partition('_')
    if not sheet.isdigit() or not parcel:
        return None
    candidates = {converted for start, end, offset in ranges if start <= int(sheet) <= end
           for converted in [f'{config.normalize_sheet(int(sheet) + offset)}_{parcel}'] if converted in parcels and village_key in parcels[converted][0]}
    return candidates.pop() if len(candidates) == 1 else None


def village_figures(person, village, notice_list=None):
    """Số liệu lũy kế hôm nay của từng thôn trong `thon` → ({khóa normalize_tdp: {'tdp', 'thua' (số thửa Bước 1), 'ho_so' (số thửa trên hồ
    sơ đã thu), 'loai': {mã loại: {'tong', 'thu_gcn', 'hoan_gcn', 'thu_don', 'hoan_don'}}}}, cảnh báo). Tổng phải làm (= Tổng phân khai
    của thôn): thửa Bước 1 thuộc thôn theo tờ bản đồ (thon.json "to_ban_do") đúng quy tắc Bước 1 Tách theo thôn — config.village_of_parcel:
    tờ chung tính cho mọi thôn có tờ đó, thôn cũ tách tính cho mọi thôn mới khai nó; thửa của phiên Bước 1 mang tên thôn mà tờ chưa gán
    thì về thôn đó; còn lại không tính, có cảnh báo. thong_ke (dict, tùy chọn) nhận {'thua': thửa của danh sách, 'tinh': cộng các thôn,
    'chung': thửa tính cho từ hai thôn, 'chua_gan': thửa không tính cho thôn nào, 'ngoai': thửa trên hồ sơ đã thu (đã về một thôn)
    chưa khớp danh sách, 'to_chua_gan': {tờ chưa gán thôn: số thửa} theo số tờ, 'khong_thon': thửa trên hồ sơ không xác định được
    thôn, 'ly_do_chua_khop': {mã của MISMATCH_REASON: số thửa} — vì sao 'ngoai' thửa đó chưa khớp, 'don_quy_doi': thửa trên đơn ghi
    số tờ xã cũ đã khớp nhờ quy đổi tờ (converted_form_sheet)} — cho dòng ghi chú (declaration_sentence)
    và sheet LƯU Ý (note_group). Thu thập / hoàn thiện / đã bàn giao: thửa trên hồ sơ (MachineSource.dossier_review), mỗi thửa MỘT thôn —
    thôn của PHIÊN OCR đã thu hồ sơ (18/11/2026: trước đó gán theo số tờ nên Tứ Sơn của Cẩm Lý, chưa quét hồ sơ nào, vẫn có 383
    thửa — số tờ trên giấy nhiều chỗ là số tờ xã cũ, trùng số với tờ hiện hành của thôn khác; nơi thu hồ sơ mới đáng tin). Thửa khớp
    danh sách (cùng Mã tờ-thửa) vào dòng loại đất của danh sách, TRỪ KHI tờ của thửa không thuộc thôn của phiên (không phải tờ chung,
    không qua thôn cũ tách) — khi đó coi là chưa khớp, lý do "thon_khac"; thửa chưa khớp vào dòng MA_NGOAI. Thửa trên ĐƠN (ô T / U
    ghi đúng số trên giấy, chưa quy đổi như cột V / W của hồ sơ GCN) không khớp / khớp tờ của thôn khác mà quy đổi số tờ theo bảng quy
    đổi tờ của địa bàn (xã cũ → tờ hiện hành) ra đúng một thửa của danh sách thuộc thôn của phiên thì tính như thửa đó (20/11/2026,
    converted_form_sheet). Phiên không mang tên một
    thôn của địa bàn: gán theo tờ như trước (thửa khớp → thôn khai tờ trước; chưa khớp → tờ đã gán thôn; không được thì không tính,
    có cảnh báo). Nhật ký quy chủ
    hỏng → ValueError. `ng` là nguồn dữ liệu: MachineSource (file dưới data/) hoặc nguồn đọc CSDL của máy chủ trung tâm — cần sheet_village,
    old_village, handover_count, read_journal, parcel_step1, dossier_review."""
    sheet_village, old_village = person.sheet_village(), person.old_village()
    by_sheet, content_declare = config.village_by_sheet(sheet_village), config.old_village_by_new_village(sheet_village, old_village)
    village_of = {to: config.normalize_tdp(items[0]) for to, items in by_sheet.items()}
    side_report = []
    try:                                         # sổ bàn giao (14/11/2026): H, I tự đếm; chưa có sổ / sổ hỏng → không đếm, không đụng H, I
        done_handover = person.handover_count() if hasattr(person, 'handover_count') else None
    except ValueError as e:
        done_handover = None
        side_report.append(f'{e} — cột Đã bàn giao VPĐK lượt này không tự đếm')
    cell_inside = dict.fromkeys(COLUMN_MACHINE, 0) | ({} if done_handover is None else dict.fromkeys(MANUAL_COLUMN, 0))
    out = {config.normalize_tdp(t): {'tdp': t, 'thua': 0, 'ho_so': 0, 'loai': {code: dict(cell_inside) for code, _ in LAND_KIND}} for t in village}
    journal = person.read_journal()
    pending_assign, b1 = Counter(), {}                 # b1: Mã tờ-thửa → ([khóa các thôn có thửa — rỗng khi tờ chưa gán], mã loại đất)
    common = 0
    for tdp, parcel in person.parcel_step1(journal):
        k_session = tdp_key(tdp)
        for m, b in parcel.items():
            if m in b1:
                continue
            items = config.village_of_parcel(by_sheet.get(_sheet_of(m)) or [], b.get('to3') or '', old_village, content_declare)
            items = [k for k in dict.fromkeys([config.normalize_tdp(t) for t in items] or [k_session]) if k in out]
            b1[m] = (items, kind_of(b))
            if not items:
                pending_assign[_sheet_of(m)] += 1
                continue
            common += len(items) > 1
            for k in items:
                out[k]['thua'] += 1
                out[k]['loai'][b1[m][1]]['tong'] += 1
    no_village = outside = conversion = 0
    sheet_list, reason = {_sheet_of(m) for m in b1}, dict.fromkeys(MISMATCH_REASON, 0)
    range = conversion_range(person.convert_sheet() if hasattr(person, 'convert_sheet') else None)
    for h in person.dossier_review():
        items, kind = b1.get(h['ma'], ((), CODE_OUTSIDE))
        k = config.normalize_tdp(h['thon'])
        if h['don'] and k in out and (kind == CODE_OUTSIDE or items and k not in items):
            m2 = converted_form_sheet(h['ma'], range, b1, k)
            if m2:                               # đơn ghi số tờ theo xã cũ (20/11/2026)
                (items, kind), conversion = b1[m2], conversion + 1
        process = None if kind != CODE_OUTSIDE else 'thieu' if not h['ma'] else 'lech_to' if h['to'] not in sheet_list else 'lech_thua'
        if k in out:                             # thôn của phiên OCR đã thu hồ sơ (18/11/2026)
            if process is None and items and k not in items:
                kind, process = CODE_OUTSIDE, 'thon_khac'            # trùng thửa của danh sách ở tờ của thôn khác: chưa coi là khớp
        else:                                    # phiên không mang tên thôn của địa bàn: theo tờ như trước
            k = items[0] if items else village_of.get(h['to'])
        if k not in out:
            no_village += 1
            continue
        if process:
            outside += 1
            reason[process] += 1
        out[k]['ho_so'] += 1
        o, column = out[k]['loai'][kind], ('thu_don', 'hoan_don') if h['don'] else ('thu_gcn', 'hoan_gcn')
        o[column[0]] += 1
        o[column[1]] += h['kiem']
        if done_handover is not None and h.get('ho_so') and config.dossier_code_key(h['ho_so']) in done_handover:
            o['giao_don' if h['don'] else 'giao_gcn'] += 1
    to = sorted(pending_assign, key=lambda t: (not t.isdigit(), int(t) if t.isdigit() else 0, t))
    if notice_list is not None:
        notice_list.update(thua=len(b1), tinh=sum(o['thua'] for o in out.values()), chung=common, chua_gan=sum(pending_assign.values()), ngoai=outside,
                        to_chua_gan={t: pending_assign[t] for t in to}, khong_thon=no_village, ly_do_chua_khop=reason, don_quy_doi=conversion)
    if pending_assign:
        side_report.append(f'{sum(pending_assign.values())} thửa ở tờ chưa gán thôn ({config.sheet_range_string(to)}) không tính cho thôn nào — '
                        f'{config.declared_locality_sentence("to")}')
    if no_village:
        side_report.append(f'{no_village} thửa trên hồ sơ đã thu không xác định được thôn (tờ chưa gán thôn, phiên OCR không mang tên thôn) — '
                        'không tính vào báo cáo')
    return out, side_report


def current_figures(person, sheets):
    """Số liệu hôm nay của từng thôn có sheet trong file báo cáo (cac_sheet = tên các sheet; chưa ghi gì) → {'tdp': {tên sheet: {'tdp',
    'thua', 'ho_so', 'loai'}}, 'bo_qua': [sheet thôn chưa có thửa Bước 1 lẫn hồ sơ], 'canh_bao': [...], 'phan_khai': thống kê cách tính
    Tổng phân khai (thong_ke của village_figures)}."""
    match_value, side_report = match_tdp_sheet(sheets)
    notice_list = {}
    sl, cb = village_figures(person, list(match_value.values()), notice_list)
    out = {'tdp': {}, 'bo_qua': [], 'canh_bao': side_report + cb, 'phan_khai': notice_list}
    for k, name in match_value.items():
        if (sl.get(k) or {}).get('thua') or (sl.get(k) or {}).get('ho_so'):
            out['tdp'][name] = sl[k]
        else:
            out['bo_qua'].append(name)
    for t in person.list_village():
        if config.normalize_tdp(t) not in match_value:
            out['canh_bao'].append(f'thôn "{t}" chưa có sheet trong file báo cáo — đổi tên file để chương trình tạo lại theo mẫu (số nhập '
                                   'tay phải nhập lại)')
    return out


def check_recalculation(nd, result):
    """Tính thử công thức bằng LibreOffice trên bản sao (không thay file báo cáo) → {'engine', 'loi', 'tong': {thôn: {...}}};
    máy không có LibreOffice → engine None."""
    if not config.find_libreoffice():
        return {'engine': None, 'loi': [], 'tong': {}}
    with tempfile.TemporaryDirectory(prefix='gtdd_bao_cao_ngay_') as d:
        src = Path(d) / 'kiem.xlsx'
        src.write_bytes(nd)
        wb = openpyxl.load_workbook(excel_io.convert_with_libreoffice(src, Path(d) / 'ra'), data_only=True)
    error, total = [], {}

    def _error(v):
        return isinstance(v, str) and v.startswith('#')
    for name in result['tdp']:
        for r in range(ROW_KIND, ROW_TOTAL + 1):
            error += [f'{name}!{get_column_letter(c)}{r} = {wb[name].cell(r, c).value}' for c in range(3, COLUMN_REMAINING + 1)
                    if _error(wb[name].cell(r, c).value)]
    ws = _sheet_total(wb)
    for r in row_total_box(ws).values():
        row = [ws.cell(r, c).value for c in range(1, TOTAL_COLUMN_COUNT + 1)]
        total[config.nfc(str(row[1]))] = {'tong': row[4], 'thu_gcn': row[5], 'hoan_gcn': row[6], 'thu_don': row[9], 'hoan_don': row[10],
                                         'con': row[13]}
        error += [f'{SHEET_TOTAL} "{row[1]}": {v}' for v in row[2:] if _error(v)]
    return {'engine': 'libreoffice', 'loi': error, 'tong': total}


def run(person, date=None, recalculate=True, email='', print_out=print):
    """Một lượt cho một địa bàn: tạo file theo mẫu nếu chưa có → tính số liệu → điền → dựng lại hai sheet tờ bản đồ thôn cũ / quy đổi
    tờ và sheet LƯU Ý → ghi file (+ json) → tính thử. → (mã thoát, kết quả).
    in_ra nhận từng dòng tường thuật (mặc định in ra màn hình; máy chủ trung tâm gom lại để lấy câu ✗ cho người dùng)."""
    date = date or datetime.now(timezone(timedelta(hours=7))).date()
    if not person.has_report():
        village = person.list_village()
        if not village:
            print_out(f'{ERR} Chưa có thôn / TDP nào trong thon.json của địa bàn — {config.declared_locality_sentence("thon")} rồi chạy lại')
            return 1, None
        person.create_report(village)
        print_out(f'{OK} Đã tạo {person.describe()} theo mẫu: {len(village)} thôn / TDP ({", ".join(village)})')
    wb = _open_report(person.file, read_only=True)
    try:
        sheets = list(wb.sheetnames)
    finally:
        wb.close()
    sl = current_figures(person, sheets)        # phần chậm (Bước 1, bảng rà soát) TRƯỚC khi mở file để ghi: số nhập tay lưu từ
    if not sl['tdp']:                           # trang trong lúc đó không bị lượt này ghi đè bằng bản đọc cũ
        print_out(f'{ERR} Chưa thôn nào có thửa Bước 1 hay hồ sơ đã thu (sheet: {", ".join(sl["bo_qua"][:5])}{"…" if len(sl["bo_qua"]) > 5 else ""})')
        for c in sl['canh_bao']:
            print_out(f'{WARN} {c}')
        return 1, None
    try:                                        # số H, I lượt trước tự đếm: ô xám còn đúng số đó mới ghi đè (sổ bàn giao, 14/11/2026)
        from_count_old = (person.read_summary() or {}).get('tu_dem')
    except ValueError:
        from_count_old = None
    wb = _open_report(io.BytesIO(person.read_report()))
    _sheet_total(wb)
    result = fill_report(wb, date, sl['tdp'], from_count_old, sl['phan_khai'], person.commune_level_name())
    result['bo_qua'], result['canh_bao'], result['phan_khai'] = sl['bo_qua'], sl['canh_bao'] + result['canh_bao'], sl['phan_khai']
    use_locality_sheet(wb, person.list_village(), person.sheet_village(), person.old_village(), person.convert_sheet())
    use_note_sheet(wb, date, sl['phan_khai'], sl['bo_qua'], person.commune_level_name())
    nd = person.save(wb)
    check = None
    if recalculate:
        try:
            check = check_recalculation(nd, result)
        except RuntimeError as e:
            check = {'engine': None, 'loi': [str(e)], 'tong': {}}
    result['tinh_lai'] = check
    person.write_summary({'phien_ban': VERSION, 'luc': datetime.now(timezone(timedelta(hours=7))).replace(tzinfo=None).isoformat(timespec='seconds'), 'may': ten_may(), 'email': email, **result})
    for name, r in result['tdp'].items():
        t = {k: sum(o[k] for o in r['loai'].values()) for k in COLUMN_MACHINE}
        bg = ''
        if all('giao_gcn' in o for o in r['loai'].values()):
            bg = (f', đã bàn giao VPĐK (sổ bàn giao) GCN {sum(o["giao_gcn"] for o in r["loai"].values())}, '
                  f'đơn {sum(o["giao_don"] for o in r["loai"].values())}')
        person_list = r['loai'][CODE_OUTSIDE]
        if person_list['thu_gcn'] or person_list['thu_don']:
            bg += f', trong đó chưa khớp danh sách phân khai GCN {person_list["thu_gcn"]}, đơn {person_list["thu_don"]}'
        print_out(f'{OK} {name}: {t["tong"]} thửa — ' + ', '.join(f'{COLUMN_NAME[k]} {t[k]}' for k in COLUMN_MACHINE if k != 'tong') + bg
              + (f' ({r["doi"]} dòng đổi)' if r['doi'] else ' (không đổi)'))
    if result['bo_qua']:
        print_out(f'   Chưa có thửa Bước 1 lẫn hồ sơ, giữ nguyên: {", ".join(result["bo_qua"])}')
    for c in result['canh_bao']:
        print_out(f'{WARN} {c}')
    print_out(f'{OK} Đã ghi {person.describe()} (ngày {date:%d/%m/%Y})')
    code = 0
    if check is not None:
        if check['engine'] is None:
            print_out(f'{WARN} Không tính thử công thức: ' + (check['loi'][0] if check['loi'] else 'máy không có LibreOffice (Excel tự tính khi mở)'))
        elif check['loi']:
            code = 1
            print_out(f'{ERR} Công thức lỗi sau khi điền: {"; ".join(check["loi"][:5])}')
        else:
            print_out(f'{OK} Công thức tính được (LibreOffice). {SHEET_TOTAL}:')
            for tdp, s in check['tong'].items():
                if tdp in result['tdp']:
                    print_out(f'   {tdp}: tổng phân khai {s["tong"]}, thu thập GCN {s["thu_gcn"]}, hoàn thiện Biểu 01 {s["hoan_gcn"]}, '
                          f'thu thập đơn {s["thu_don"]}, hoàn thiện đơn {s["hoan_don"]}, còn phải làm {s["con"]}')
    return code, result


# ---------------------------------------------------------------- lịch (Task Scheduler) và dòng lệnh
def schedule_command(hour):
    py = Path(sys.executable)
    exe = py.with_name('pythonw.exe') if py.with_name('pythonw.exe').exists() else py   # pythonw: không bật cửa sổ đen
    tr = f'"{exe}" -X utf8 "{Path(__file__).resolve()}" --lich'
    if len(tr) > 261:
        raise ValueError(f'Lệnh lịch dài {len(tr)} ký tự, Task Scheduler chỉ nhận 261 — chuyển dự án vào thư mục có đường dẫn ngắn hơn')
    return ['schtasks', '/Create', '/F', '/SC', 'HOURLY', '/MO', str(hour), '/TN', SCHEDULE_NAME, '/TR', tr]


def _schtasks(command, run_command):
    r = run_command(command, capture_output=True, text=True, errors='replace')
    return r.returncode, (r.stdout or '') + (r.stderr or '')


def _run_machine(locality, a):
    try:
        code, _ = run(MachineSource(locality), recalculate=not a.khong_tinh_lai, email=os.environ.get('GTDD_NGUOI', ''))
        return code
    except PermissionError:
        print(f'{ERR} {locality}: không ghi được file báo cáo — đang mở trong Excel? Đóng rồi chạy lại')
        return 1
    except OSError as e:
        print(f'{ERR} {locality}: không ghi được file báo cáo ({e}) — chạy lại')
        return 1
    except ValueError as e:
        print(f'{ERR} {locality}: {e}')
        return 1
    except Exception as e:  # noqa: BLE001 — lịch 2 giờ/lần: một địa bàn lỗi (sổ hỏng, tien_do thiếu khóa) không dừng các địa bàn sau (11/11/2026)
        print(f'{ERR} {locality}: lỗi chương trình ({type(e).__name__}: {e}) — báo người bảo trì; địa bàn khác vẫn cập nhật')
        return 1


def _schedule(a):
    """Một lượt mọi địa bàn trên máy (lịch 2 giờ/lần): địa bàn chưa có file báo cáo thì bỏ qua (không tự tạo)."""
    code = 0
    for db in config.list_localities(config.DATA_ROOT):
        if not MachineSource(db).has_report():
            print(f'{WARN} {db}: chưa có file báo cáo ngày — bỏ qua')
            continue
        code = _run_machine(db, a) or code
    return code


def main(argv=None, run_command=subprocess.run):
    p = argparse.ArgumentParser(description='Báo cáo công việc hằng ngày cho xã / phường: tạo file theo mẫu (sheet TỔNG HỢP + mỗi thôn '
                                            'một sheet sáu dòng loại đất) và ghi số liệu lũy kế hôm nay của từng thôn; Tổng phân khai '
                                            'tự tính từ danh sách phân loại Bước 1 chia theo thôn dựa trên tờ bản đồ (như Bước 1 Tách '
                                            'theo thôn); cuối file có sheet tờ bản đồ thôn cũ, sheet quy đổi tờ bản đồ và sheet lưu ý (thửa ở tờ '
                                            'chưa gán thôn…)')
    config.add_locality_argument(p)
    p.add_argument('--khong-tinh-lai', action='store_true', help='không tính thử công thức bằng LibreOffice sau khi ghi')
    g = p.add_mutually_exclusive_group()
    g.add_argument('--lich', action='store_true', help='một lượt mọi địa bàn đã có file, ghi log data/_he_thong/bao_cao_ngay/<ngày>.log (lịch gọi)')
    g.add_argument('--cai-lich', action='store_true', help='đăng ký Task Scheduler chạy --lich định kỳ (máy quản trị)')
    g.add_argument('--go-lich', action='store_true', help='gỡ lịch đã đăng ký')
    p.add_argument('--gio', type=int, default=2, help='với --cai-lich: mấy giờ một lượt (mặc định 2)')
    a = p.parse_args(argv)
    if a.cai_lich or a.go_lich:
        try:
            command = schedule_command(a.gio) if a.cai_lich else ['schtasks', '/Delete', '/F', '/TN', SCHEDULE_NAME]
        except ValueError as e:
            print(f'{ERR} {e}')
            return 1
        code, out = _schtasks(command, run_command)
        if code:
            print(f'{ERR} schtasks lỗi (mã {code}): {out.strip()}')
            return 1
        print(f'{OK} ' + (f'Đã đặt lịch "{SCHEDULE_NAME}" mỗi {a.gio} giờ (Task Scheduler, tài khoản Windows đang đăng nhập)'
                          if a.cai_lich else f'Đã gỡ lịch "{SCHEDULE_NAME}"'))
        return 0
    if a.lich:
        folder = Path(config.SYSTEM_DIR) / 'bao_cao_ngay'
        folder.mkdir(parents=True, exist_ok=True)
        with open(folder / f'{datetime.now():%Y-%m-%d}.log', 'a', encoding='utf-8') as f, \
                contextlib.redirect_stdout(f), contextlib.redirect_stderr(f):
            print(f'--- {datetime.now():%Y-%m-%d %H:%M:%S}')
            return _schedule(a)
    config.apply_locality(a)
    return _run_machine(config.LOCALITY, a)


if __name__ == '__main__':
    sys.exit(main())
