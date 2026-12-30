"""
Báo cáo công việc hằng ngày cho xã / phường: file Excel dựng từ mẫu trong code (tao_mau — theo khung file "BÁO CÁO CÔNG VIỆC" người dùng
gửi 12/11/2026, thay mẫu "BÁO CÁO HẰNG NGÀY" mỗi ngày một dòng của 09/11/2026): sheet TỔNG HỢP mỗi thôn / TDP một dòng lấy số từ sheet
thôn bằng công thức, mỗi thôn / TDP trong thon.json một sheet sáu dòng loại đất. File tự tạo khi địa bàn chưa có (tab Báo cáo ngày của
trang Tiến độ hoặc lượt chạy đầu), rồi mỗi lượt ghi đè số LŨY KẾ đến lúc chạy của từng thôn — không còn dòng theo ngày.

Sheet thôn, dòng 7–12 = Đất ở có chủ / không chủ, Đất NN có chủ / không chủ, Đất khác có chủ / không có chủ:
  C  Tổng phải làm           thửa của danh sách phân loại Bước 1 thuộc thôn, theo loại đó. Thửa thuộc thôn theo TỜ BẢN ĐỒ của thôn — cùng
                             quy tắc với Bước 1 chế độ Tách theo thôn (config.thon_cua_thua; người dùng 17/11/2026: "Tổng phân khai là danh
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
                             data/<địa bàn>/ban_giao/so_ban_giao.xlsx — H hồ sơ GCN, I đơn ĐKĐĐ; ô tự đếm nền xám (MAU_TU). Số NHẬP TAY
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
tạo theo khung cũ được đổi sang khung này ở lượt chạy đầu (cap_nhat_khung). Thửa thuộc thôn theo tờ bản đồ trong thon.json "to_ban_do" (phiên
Bước 1 chạy riêng cho thôn thì thửa của phiên đó ở tờ chưa gán cũng thuộc thôn); thửa ở tờ chưa gán thôn và thửa trên hồ sơ không xác
định được thôn không tính, có cảnh báo. Thôn chưa có thửa Bước 1 lẫn hồ sơ thì sheet giữ nguyên. Chỉ chế độ máy (như trang Tiến độ).
Hai sheet cuối file, DỰNG LẠI mỗi lượt ghi (17/11/2026): "TỜ BẢN ĐỒ THÔN CŨ" — mỗi thôn, tờ hiện hành của thôn, các thôn cũ gộp vào kèm xã
cũ, tờ theo số của xã cũ và tờ hiện hành tương ứng (thon.json "to_ban_do" / "thon_cu"); "QUY ĐỔI TỜ BẢN ĐỒ" — bảng quy đổi tờ xã cũ (3
cấp) → tờ hiện hành (2 cấp) của địa bàn (config.quy_doi_to). Chưa khai thì dòng ghi "(chưa khai)".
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
SHEET_TONG = 'TỔNG HỢP'
TIEN_TO_KY = 'Kỳ theo dõi:'                  # ô A2 của TỔNG HỢP: "Kỳ theo dõi: <chữ nhập tay>"; sheet thôn tham chiếu ô này
DONG_THON = 6                                # TỔNG HỢP: dòng thôn đầu tiên (dòng 3–5 là tiêu đề bảng)
COT_PHAN_KHAI = (3, 4)                       # TỔNG HỢP C, D: Phân khai 2026 / 2027 — nhập tay, không bắt buộc (không còn cộng vào E)
SO_COT_GOC = 14                              # TỔNG HỢP: A–N là khung gốc của mẫu (H, I trống — ẩn); tiêu đề và ghi chú gộp ô A–N
SO_COT_TONG = 20                             # TỔNG HỢP: thêm O–T khối "Chưa khớp danh sách phân khai" (17/11/2026)
# TỔNG HỢP: cột → cột của sheet thôn. F–M (trong danh sách phân khai) = dòng TỔNG CỘNG − dòng "Chưa khớp danh sách"; O–T = dòng "Chưa khớp danh
# sách"; E Tổng phân khai = ô C, N Còn phải làm = ô J của dòng TỔNG CỘNG (17/11/2026)
O_THON_TRONG_TONG = {6: 'D', 7: 'E', 10: 'F', 11: 'G', 12: 'H', 13: 'I'}
O_NGOAI_TRONG_TONG = {15: 'D', 16: 'E', 17: 'F', 18: 'G', 19: 'H', 20: 'I'}
TIEN_TO_GHI_CHU = 'Ghi chú:'                 # TỔNG HỢP, ô A cách dòng TỔNG CỘNG một dòng: cách tính Tổng phân khai của lượt chạy gần nhất
SHEET_THON_CU, SHEET_QUY_DOI = 'TỜ BẢN ĐỒ THÔN CŨ', 'QUY ĐỔI TỜ BẢN ĐỒ'      # hai sheet cuối file, dựng lại mỗi lượt ghi
SHEET_LUU_Y = 'LƯU Ý'                        # sheet cuối cùng: các lưu ý của lượt chạy gần nhất (thửa ở tờ chưa gán thôn…) — 18/11/2026
SHEET_PHU = (SHEET_THON_CU, SHEET_QUY_DOI, SHEET_LUU_Y)      # sheet dựng bằng _sheet_phu — không phải sheet thôn, trang hiện thành bảng
DONG_COT_PHU = 4                             # hai sheet đó: A1 tiêu đề, A2 chú thích, dòng 4 tên cột (cột A là STT), dữ liệu từ dòng 5
CHUA_KHAI = '(chưa khai)'
MA_NGOAI = 'ngoai'                           # dòng cuối của LOAI_DAT: thửa trên hồ sơ KHÔNG có trong danh sách phân loại (17/11/2026)
LOAI_DAT = (('o_co', 'Đất ở có chủ'), ('o_khong', 'Đất ở không chủ'), ('nn_co', 'Đất NN có chủ'), ('nn_khong', 'Đất NN không chủ'),
            ('khac_co', 'Đất khác có chủ'), ('khac_khong', 'Đất khác không có chủ'), (MA_NGOAI, 'Chưa khớp danh sách phân khai'))
DONG_LOAI = 7                                # sheet thôn: dòng loại đất đầu (7–12), dòng 13 Chưa khớp danh sách phân khai, dòng 14 TỔNG CỘNG
DONG_TONG = DONG_LOAI + len(LOAI_DAT)
DONG_NGOAI = DONG_TONG - 1                   # dòng trống trước TỔNG CỘNG của mẫu gốc — nay là dòng MA_NGOAI
COT_MAY = {'tong': 3, 'thu_gcn': 4, 'hoan_gcn': 5, 'thu_don': 6, 'hoan_don': 7}      # C–G: máy ghi đè mỗi lượt
COT_TAY = {'giao_gcn': 8, 'giao_don': 9}     # H, I: Đã bàn giao VPĐK — nhập tay
COT_CON, COT_NGAY = 10, 11                   # J: còn lại phải làm (công thức); K: ngày thực hiện
SO_COT_THON = 11
TEN_COT = {'tong': 'tổng phải làm', 'thu_gcn': 'thu thập GCN', 'hoan_gcn': 'hoàn thiện Biểu 01', 'thu_don': 'thu thập đơn',
           'hoan_don': 'hoàn thiện đơn'}
# Vì sao một thửa trên hồ sơ chưa khớp danh sách phân loại (18/11/2026 — người dùng: "có tận 3000 hồ sơ ngoài danh sách phân khai cơ
# à"; phần lớn là chưa đối chiếu được chứ không phải nằm ngoài phân khai): mã → (nhãn ở sheet LƯU Ý, giải thích)
LY_DO_CHUA_KHOP = {
    'thieu': ('Chưa có tờ / thửa bản đồ địa chính', 'Ô tờ / thửa bản đồ địa chính của dòng rà soát còn trống (hồ sơ GCN: cột V, W; đơn: '
              'cột T, U) nên chưa có gì để so với danh sách — điền ở trang Rà soát OCR rồi cập nhật lại.'),
    'lech_thua': ('Số thửa không có trên tờ đó của danh sách', 'Tờ có trong danh sách phân loại nhưng số thửa thì không — thường do số thửa '
                  'ghi trên GCN cũ không trùng số thửa của bản đồ hiện hành; cần đối chiếu từng hồ sơ.'),
    'lech_to': ('Tờ không có trong danh sách', 'Cả tờ bản đồ đó không có trong danh sách phân loại — có thể nằm ngoài phân khai, hoặc số tờ '
                'chưa quy đổi về tờ hiện hành.'),
    'thon_khac': ('Trùng thửa của danh sách nhưng ở tờ của thôn khác', 'Số tờ + số thửa trên hồ sơ trùng một thửa của danh sách, nhưng tờ đó '
                  'thuộc thôn khác với thôn đã thu hồ sơ (không phải tờ chung với thôn ấy) — thường do giấy ghi số tờ theo xã cũ, trùng số '
                  'với tờ hiện hành của thôn khác; chưa coi là khớp, cần đối chiếu từng hồ sơ.'),
}
CAU_LY_DO_CHUA_KHOP = {'thieu': 'chưa có tờ / thửa bản đồ địa chính', 'lech_thua': 'có số thửa không có trên tờ đó của danh sách',
                       'lech_to': 'ở tờ không có trong danh sách',
                       'thon_khac': 'trùng thửa của danh sách nhưng ở tờ của thôn khác (có thể là số tờ xã cũ)'}   # vế của từng lý do trong
#                                                                                                    dòng "Ghi chú: …" của TỔNG HỢP
TIEU_DE_TRONG, TIEU_DE_NGOAI = 'Triển khai thực hiện — trong danh sách phân khai', 'Chưa khớp danh sách phân khai'     # TỔNG HỢP F3, O3
MAU_KY_TU_DONG = re.compile(r'đến \d{2}/\d{2}/\d{4}')       # kỳ theo dõi do lượt chạy tự ghi (chưa ai nhập tay) — lượt sau ghi lại ngày mới
TEN_TOM_TAT = 'bao_cao_ngay.json'
PHIEN_BAN = 3                                # của bao_cao_ngay.json; bản 2 (mẫu mỗi ngày một dòng) không đọc nữa
TEN_LICH = 'GTDD bao cao ngay'

# ---- mẫu (màu, chữ theo file người dùng gửi 12/11/2026)
FONT = 'Times New Roman'
MAU_DAU_BANG, MAU_NHAP, MAU_TONG, MAU_DO = 'FAE2D5', 'FFF1D6', 'DDF4E5', 'FF0000'
MAU_TU = 'EDEDED'                            # H, I tự đếm từ sổ bàn giao (14/11/2026) — nền xám phân biệt với số nhập tay (MAU_NHAP)
DD_SO, DD_NGAY = '#,##0', 'd/m/yyyy'


def _tien_do():
    """ui/core/tien_do.py (thuần Python, không streamlit): đếm thửa Bước 1, đọc phiên — cùng quy tắc với trang Tiến độ."""
    ui = str(Path(config.PROJECT_ROOT) / 'ui')
    if ui not in sys.path:
        sys.path.insert(0, ui)
    from core import tien_do
    return tien_do


# ---------------------------------------------------------------- hàm thuần trên mẫu
def khoa_tdp(ten):
    """Khóa ghép tên sheet ↔ thôn / TDP: bỏ tiền tố "TDP" / "Tổ dân phố", dấu cách thừa, NFC, không phân biệt hoa/thường."""
    return config.chuan_tdp(config.tdp_tu_ten_file(ten) or ten)


def khop_sheet_tdp(ten_sheet):
    """{khóa thôn: tên sheet} của file, bỏ sheet TỔNG HỢP và hai sheet tờ bản đồ thôn cũ / quy đổi tờ; hai sheet cùng khóa → giữ sheet
    đầu. → (khớp, cảnh báo)."""
    khop, canh_bao = {}, []
    khong_thon = {config.chuan_tdp(s) for s in (SHEET_TONG, *SHEET_PHU)}
    for ten in ten_sheet:
        if config.chuan_tdp(ten) in khong_thon:                        # tên sheet gõ dấu tổ hợp / hoa thường khác vẫn nhận ra
            continue
        k = khoa_tdp(ten)
        if not k:
            continue
        if k in khop:
            canh_bao.append(f'sheet "{ten}" trùng thôn / TDP với sheet "{khop[k]}" — bỏ qua')
            continue
        khop[k] = ten
    return khop, canh_bao


def ten_sheet(ten):
    """Tên sheet Excel hợp lệ từ tên thôn (≤ 31 ký tự, không []:*?/\\)."""
    for c in '[]:*?/\\':
        ten = ten.replace(c, ' ')
    return ' '.join(ten.split())[:31]


def chu_thon(cap_xa):
    """Chữ gọi thôn theo cấp của địa bàn (config.cap_xa): xã có 'Thôn', phường có 'TDP'; chưa biết → ''."""
    return {'Xã': 'Thôn', 'Phường': 'TDP'}.get(cap_xa, '')


def _o(ws, o, gia_tri=None, *, dam=False, mau_chu=None, nen=None, dinh_dang=None, canh=None, doc='center', xuong_dong=False, vien=True,
       chu=False):
    """chu: ô nhận chữ tự do (tên thôn, ô sheet phụ) — chữ '=…' giữ là ô chữ (excel_io.dat_chu), không thành công thức; công thức của
    báo cáo (tổng, tham chiếu) gán với chu=False."""
    c = ws[o] if isinstance(o, str) else ws.cell(*o)
    if gia_tri is not None:
        c.value = gia_tri
        if chu:
            excel_io.chu_thuan(c)
    c.font = Font(name=FONT, size=11, bold=dam, color=mau_chu)
    if nen:
        c.fill = PatternFill('solid', fgColor=nen)
    if dinh_dang:
        c.number_format = dinh_dang
    c.alignment = Alignment(horizontal=canh, vertical=doc, wrap_text=xuong_dong)
    if vien:
        m = Side(style='thin')
        c.border = Border(left=m, right=m, top=m, bottom=m)
    return c


def _tham_chieu(ten, o):
    return f"='{ten.replace(chr(39), chr(39) * 2)}'!{o}"


def _dau_bang(ws, vung, chu, **kw):
    """Ô tiêu đề bảng (gộp `vung` 'A3:A5' nếu là vùng): nền hồng nhạt, đậm, giữa, xuống dòng, viền mọi ô của vùng."""
    for hang in ws[vung] if ':' in vung else ((ws[vung],),):
        for c in hang:
            _o(ws, c.coordinate, dam=True, nen=MAU_DAU_BANG, canh='center', xuong_dong=True, **kw)
    if ':' in vung:
        ws.merge_cells(vung)
    ws[vung.split(':')[0]].value = chu


def tao_mau(ten_dia_ban, thon, cap_xa='', ky=''):
    """Workbook báo cáo trắng theo khung 12/11/2026: sheet TỔNG HỢP + mỗi thôn trong `thon` một sheet (theo thứ tự). cap_xa ('Xã' /
    'Phường' — config.cap_xa) quyết định chữ "XÃ …" / "THÔN …" ở tiêu đề; ky → ô A2 "Kỳ theo dõi: …". Thôn trống → ValueError."""
    thon = [t for t in thon if str(t).strip()]
    if not thon:
        raise ValueError(f'không có thôn / TDP nào để tạo sheet — {config.cau_khai_dia_ban("thon")}')
    ten_dia_ban, goi = str(ten_dia_ban or '').strip(), chu_thon(cap_xa)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = SHEET_TONG
    cuoi, dong_tong = DONG_THON + len(thon) - 1, DONG_THON + len(thon)
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=SO_COT_GOC)
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=SO_COT_GOC)
    _o(ws, 'A1', f'BÁO CÁO TỔNG HỢP TIẾN ĐỘ CSDL ĐẤT ĐAI — {f"{cap_xa} {ten_dia_ban}".strip().upper()}', dam=True, canh='center', vien=False)
    _o(ws, 'A2', f'{TIEN_TO_KY} {ky}'.rstrip(), dam=True, canh='center', vien=False)
    for vung, chu in (('A3:A5', 'STT'), ('B3:B5', {'Thôn': 'Tên thôn', 'TDP': 'Tên TDP'}.get(goi, 'Tên thôn / TDP')), ('C3:C5', 'Phân khai\n 2026'), ('D3:D5', 'Phân khai \n2027'),
                      ('E3:E5', 'Tổng Phân khai 2026-2027'), ('F3:M3', TIEU_DE_TRONG), ('F4:G4', 'Đã cấp GCN'), ('H4', None),
                      ('I4', None), ('J4:K4', 'Đơn đăng ký'), ('L4:M4', 'Đã bàn giao \nVPĐK'), ('F5', 'Thu thập (GCN, CCCD)'),
                      ('G5', 'Hoàn thiện (Biểu 01)'), ('H5', None), ('I5', None), ('J5', 'Thu thập Đơn đăng ký'),
                      ('K5', 'Hoàn thiện Đơn đăng ký'), ('L5', 'Đã cấp GCN'), ('M5', 'Đơn đăng ký'), ('N3:N5', 'Còn phải làm')):
        _dau_bang(ws, vung, chu)
    for r, cao in ((3, 39), (4, 39), (5, 51)):
        ws.row_dimensions[r].height = cao
    for i, t in enumerate(thon):
        r = DONG_THON + i
        ws.row_dimensions[r].height = 24.75
        _o(ws, (r, 1), i + 1, canh='center')
        _o(ws, (r, 2), t, chu=True)
        for c in range(3, SO_COT_GOC + 1):                          # công thức lấy số từ sheet thôn: cap_nhat_khung
            _o(ws, (r, c), dinh_dang=DD_SO)
    _o(ws, (dong_tong, 1), dam=True)
    _o(ws, (dong_tong, 2), 'TỔNG CỘNG', dam=True)
    for c in range(3, SO_COT_GOC + 1):
        cot = get_column_letter(c)                                   # H, I: cột trống của mẫu — không cộng
        _o(ws, (dong_tong, c), None if c in (8, 9) else f'=SUM({cot}{DONG_THON}:{cot}{cuoi})', dam=True, dinh_dang=DD_SO)
    for c, w in zip('ABCDEFGHIJKLMN', (4.2, 16, 9.4, 9.4, 11, 9.4, 10.4, 4, 4, 10.1, 10.4, 12.1, 12.6, 10.4)):
        ws.column_dimensions[c].width = w
    ws.freeze_panes = f'C{DONG_THON}'
    _trang_in(ws)
    for t in thon:
        _sheet_thon(wb.create_sheet(ten_sheet(t)), t, goi)
    cap_nhat_khung(wb)
    return wb


def _sheet_thon(ws, thon, goi):
    ws.merge_cells('A1:K1')
    ws.merge_cells('A2:K2')
    _o(ws, 'A1', f'THEO DÕI TIẾN ĐỘ — {f"{goi} {thon}".strip().upper()}', dam=True, canh='left', vien=False)
    _o(ws, 'A2', _tham_chieu(SHEET_TONG, 'A2'), dam=True, canh='left', vien=False)
    for vung, chu in (('A4:A6', 'STT'), ('B4:B6', 'Loại đất'), ('C4:C6', 'Tổng phải làm'), ('D4:I4', 'Triển khai thực hiện'),
                      ('D5:E5', 'Đã cấp GCN'), ('F5:G5', 'Đơn đăng ký'), ('H5:I5', 'Đã bàn giao \nVPĐK'), ('D6', 'Thu thập (GCN, CCCD)'),
                      ('E6', 'Hoàn thiện (Biểu 01)'), ('F6', 'Thu thập Đơn đăng ký'), ('G6', 'Hoàn thiện Đơn đăng ký'), ('H6', 'Đã cấp GCN'),
                      ('I6', 'Đơn đăng ký'), ('K4:K6', 'Ngày thực hiện')):
        _dau_bang(ws, vung, chu)
    _dau_bang(ws, 'J4:J6', 'Còn lại phải làm', mau_chu=MAU_DO)
    for r, cao in ((4, 39), (5, 30), (6, 45), (DONG_TONG, 28.5)):
        ws.row_dimensions[r].height = cao
    for i in range(len(LOAI_DAT)):
        _dong_loai(ws, i)
    for c in range(1, SO_COT_THON + 1):
        _o(ws, (DONG_TONG, c), dam=True, nen=MAU_TONG, dinh_dang=DD_SO)
    ws.cell(DONG_TONG, 2).value = 'TỔNG CỘNG'
    _cong_thuc_tong_thon(ws)
    for c, w in zip('ABCDEFGHIJK', (4.5, 22, 11.9, 9.4, 10.4, 10.1, 10.4, 12.1, 12.6, 11, 14.6)):
        ws.column_dimensions[c].width = w
    _trang_in(ws)


def _dong_loai(ws, i):
    """Dòng thứ i của LOAI_DAT ở sheet thôn: STT, nhãn, ô số nền nhập, công thức Còn lại, ô ngày. Dòng Chưa khớp danh sách phân khai không
    thuộc phân khai: ô Tổng phải làm và Còn lại để trống."""
    (ma, nhan), r = LOAI_DAT[i], DONG_LOAI + i
    ws.row_dimensions[r].height = 21.75
    _o(ws, (r, 1), i + 1, canh='center')
    _o(ws, (r, 2), nhan, xuong_dong=True)
    for k, c in list(COT_MAY.items()) + list(COT_TAY.items()):
        _o(ws, (r, c), nen=None if (ma, k) == (MA_NGOAI, 'tong') else MAU_NHAP, dinh_dang=DD_SO)
    _o(ws, (r, COT_CON), None if ma == MA_NGOAI else f'=C{r}-H{r}-I{r}', dinh_dang=DD_SO)
    _o(ws, (r, COT_NGAY), nen=MAU_NHAP, dinh_dang=DD_NGAY)


def _cong_thuc_tong_thon(ws):
    """Dòng TỔNG CỘNG của sheet thôn: C–I cộng cột (cả dòng Chưa khớp danh sách), J cộng Còn lại của sáu dòng loại đất — chỉ phần trong
    danh sách phân khai."""
    for c in range(3, 10):
        cot = get_column_letter(c)
        ws.cell(DONG_TONG, c).value = f'=SUM({cot}{DONG_LOAI}:{cot}{DONG_NGOAI})'
    ws.cell(DONG_TONG, COT_CON).value = f'=SUM(J{DONG_LOAI}:J{DONG_NGOAI - 1})'


def _trang_in(ws):
    """In ngang, co vừa một trang ngang (bảng không tràn cột cuối sang trang sau)."""
    ws.page_setup.orientation = 'landscape'
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0


def _ngay(v):
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if isinstance(v, str):
        for mau in ('%d/%m/%Y', '%Y-%m-%d'):
            try:
                return datetime.strptime(v.strip(), mau).date()
            except ValueError:
                pass
    return None


def _so(v):
    """Số nguyên của một ô (trống / chữ / công thức → 0)."""
    try:
        return int(round(float(v))) if v not in (None, '') and not isinstance(v, bool) else 0
    except (TypeError, ValueError):
        return 0


def _so_tay(v):
    """Số nhập tay của một ô: trống → None (giữ "chưa nhập" khác 0)."""
    return _so(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _sheet_tong(wb):
    ten = next((s for s in wb.sheetnames if config.chuan_tdp(s) == config.chuan_tdp(SHEET_TONG)), None)
    if ten is None:
        raise ValueError(f'file báo cáo không có sheet {SHEET_TONG} — không phải file theo mẫu hiện hành: đổi tên / xóa file để chương '
                         'trình tạo lại theo mẫu')
    return wb[ten]


def dong_tong_hop(ws):
    """{khóa thôn: số dòng} của sheet TỔNG HỢP (cột B từ dòng 6 tới trước dòng TỔNG CỘNG)."""
    out = {}
    for r in range(DONG_THON, ws.max_row + 1):
        ten = ws.cell(r, 2).value
        if ten in (None, ''):
            continue
        if config.chuan_tdp(str(ten)) == config.chuan_tdp('TỔNG CỘNG'):
            break
        out.setdefault(khoa_tdp(str(ten)), r)
    return out


def _dat_ngay(ws, r, ngay):
    ws.cell(r, COT_NGAY).value = datetime(ngay.year, ngay.month, ngay.day)
    ws.cell(r, COT_NGAY).number_format = DD_NGAY


def la_tu_dem(c):
    """Ô H / I đang là số tự đếm (nền MAU_TU)."""
    mau = getattr(getattr(c.fill, 'fgColor', None), 'rgb', None)
    return isinstance(mau, str) and mau.upper().endswith(MAU_TU)


def _nen(c, mau):
    c.fill = PatternFill('solid', fgColor=mau)


def dien_sheet_thon(ws, ngay, so_lieu, tu_dem_cu=None, tu_dem=None):
    """Ghi đè C–G các dòng của LOAI_DAT (sáu loại đất + Chưa khớp danh sách phân khai — dòng này không ghi C) bằng so_lieu {mã loại: {'tong', 'thu_gcn', 'hoan_gcn', 'thu_don', 'hoan_don'
    [, 'giao_gcn', 'giao_don' — tự đếm từ sổ bàn giao; không có khi chưa có sổ / sổ không đọc được]}}. H, I: ô trống, hoặc ô nền MAU_TU
    còn đúng số lượt trước tự đếm (tu_dem_cu {mã loại: [H, I]} — không biết thì nhận mọi ô xám) → ghi số tự đếm, nền xám; ô khác là số
    nhập tay, giữ (ô xám mà số khác lượt trước = người gõ đè trong Excel → chuyển nền nhập tay). Dòng có số D–I khác lượt trước → K = ngay.
    tu_dem (dict, tùy chọn) nhận {mã loại: [số H tự đếm | None, số I tự đếm | None]}. → số dòng đổi."""
    doi = 0
    tu_dem = {} if tu_dem is None else tu_dem
    tu_dem_cu = tu_dem_cu or {}
    for i, (ma, _) in enumerate(LOAI_DAT):
        r, s = DONG_LOAI + i, so_lieu[ma]
        cu = [_so(ws.cell(r, c).value) for k, c in COT_MAY.items() if k != 'tong'] + [_so(ws.cell(r, c).value) for c in COT_TAY.values()]
        for k, c in COT_MAY.items():
            if (ma, k) != (MA_NGOAI, 'tong'):
                ws.cell(r, c).value = int(s[k])
        tu_dem[ma] = [None, None]
        for j, (k, c) in enumerate(COT_TAY.items()):
            o = ws.cell(r, c)
            v, truoc = _so_tay(o.value), (tu_dem_cu.get(ma) or [None, None])[j]
            if k not in s:                                 # sổ bàn giao không đọc được: không đụng H, I, giữ số tự đếm lượt trước
                tu_dem[ma][j] = truoc
                continue
            if v is None or (la_tu_dem(o) and (truoc is None or v == truoc)):
                o.value = int(s[k])
                _nen(o, MAU_TU)
                tu_dem[ma][j] = int(s[k])
            elif la_tu_dem(o):
                _nen(o, MAU_NHAP)                          # gõ đè số tự đếm trong Excel: thành số nhập tay
        moi = [int(s[k]) for k in COT_MAY if k != 'tong'] + [_so(ws.cell(r, c).value) for c in COT_TAY.values()]   # trống ≡ 0
        if cu != moi:
            _dat_ngay(ws, r, ngay)
            doi += 1
    return doi


def _so_viet(n):
    return f'{n:,}'.replace(',', '.')


def cau_phan_khai(tk):
    """Câu ghi chú cách tính của bảng TỔNG HỢP từ thống kê của so_lieu_thon (thong_ke): {'thua' (thửa của danh sách phân loại), 'tinh'
    (cộng các thôn), 'chung' (thửa tính cho từ hai thôn), 'chua_gan' (thửa ở tờ chưa gán thôn), 'ngoai' (thửa trên hồ sơ đã thu chưa
    khớp danh sách), 'ly_do_chua_khop' ({mã lý do: số thửa} — câu nêu số của từng lý do có thửa)}."""
    cau = [f'Tổng phân khai 2026-2027 là số thửa của danh sách phân loại (Bước 1) chia theo thôn dựa trên tờ bản đồ của thôn (Phân khai '
           f'2026 / 2027 nhập tay nếu chia theo năm, không cộng vào tổng). Danh sách có {_so_viet(tk["thua"])} thửa']
    if tk['chung']:
        cau.append(f'{_so_viet(tk["chung"])} thửa ở tờ chung của nhiều thôn tính cho mọi thôn có tờ đó nên cộng các thôn ra '
                   f'{_so_viet(tk["tinh"])} — dòng TỔNG CỘNG ghi số thửa không trùng: {_so_viet(tk["thua"] - tk["chua_gan"])}')
    if tk['chua_gan']:
        cau.append(f'{_so_viet(tk["chua_gan"])} thửa ở tờ chưa gán thôn chưa tính cho thôn nào')
    cau = '; '.join(cau) + '.'
    if tk.get('ngoai'):                          # người dùng 18/11/2026: "Ghi chú vào excel luôn" — số thật của từng lý do, mỗi lượt ghi lại
        ly_do = tk.get('ly_do_chua_khop') or {}
        chi_tiet = ', '.join(f'{_so_viet(ly_do[ma])} thửa {chu}' for ma, chu in CAU_LY_DO_CHUA_KHOP.items() if ly_do.get(ma))
        cau += (f' {_so_viet(tk["ngoai"])} thửa trên hồ sơ đã thu chưa khớp được với danh sách phân khai — không có nghĩa là nằm ngoài '
                f'phân khai{": " + chi_tiet if chi_tiet else ""}. Các thửa này tính riêng ở khối {TIEU_DE_NGOAI}, không tính vào Còn '
                f'phải làm (chi tiết ở sheet {SHEET_LUU_Y}).')
    return cau


def _dong_tong_cong(ws):
    """Số dòng TỔNG CỘNG của sheet TỔNG HỢP (cột B); không thấy → None."""
    return next((r for r in range(DONG_THON, ws.max_row + 1)
                 if config.chuan_tdp(str(ws.cell(r, 2).value or '')) == config.chuan_tdp('TỔNG CỘNG')), None)


def _o_ghi_chu(ws):
    """Ô ghi chú của sheet TỔNG HỢP (cột A, cách dòng TỔNG CỘNG một dòng) nếu đang trống hoặc đang là ghi chú của chương trình — ô có
    chữ khác (người dùng tự gõ vào file) → None, không đụng."""
    r = _dong_tong_cong(ws)
    o = ws.cell(r + 2, 1) if r else None
    return o if o is not None and (o.value in (None, '') or str(o.value).startswith(TIEN_TO_GHI_CHU)) else None


def cap_nhat_khung(wb, thong_ke=None):
    """Đưa workbook về khung hiện hành — tao_mau gọi cho file mới, mỗi lượt chạy gọi cho file đang có (file tạo theo khung cũ được đổi
    tại đây; số nhập tay C, D của TỔNG HỢP và H, I của sheet thôn giữ nguyên; gọi lại nhiều lần không đổi gì thêm):
    - sheet thôn: dòng 13 thành dòng "Chưa khớp danh sách phân khai" (file cũ: dòng trống), dòng TỔNG CỘNG theo _cong_thuc_tong_thon
      (17/11/2026: C không còn = IF(tổng phân khai nhập tay > 0, …));
    - TỔNG HỢP: E = Tổng phải làm của thôn (trước 17/11/2026: = C + D nhập tay), F–M = phần trong danh sách phân khai, N = Còn lại
      phải làm của thôn, thêm khối O–T Chưa khớp danh sách phân khai (17/11/2026), ẩn hai cột trống H, I;
    - thong_ke (so_lieu_thon) → dòng TỔNG CỘNG của TỔNG HỢP ghi Tổng phân khai = số thửa KHÔNG TRÙNG của danh sách đã về ít nhất một
      thôn (thửa ở tờ chung tính cho nhiều thôn nên cộng cột sẽ lớn hơn — 18/11/2026), Còn phải làm của dòng đó = số ấy − đã bàn giao
      trong danh sách; ghi lại dòng "Ghi chú: …" dưới dòng TỔNG CỘNG."""
    ws_tong = _sheet_tong(wb)
    dong, dong_tong = dong_tong_hop(ws_tong), _dong_tong_cong(ws_tong)
    if ws_tong.cell(3, 15).value in (None, ''):                      # tiêu đề khối O–T: dựng một lần (ô đã gộp không định dạng lại được)
        for vung, chu in (('O3:T3', TIEU_DE_NGOAI), ('O4:P4', 'Đã cấp GCN'), ('Q4:R4', 'Đơn đăng ký'), ('S4:T4', 'Đã bàn giao \nVPĐK'),
                          ('O5', 'Thu thập (GCN, CCCD)'), ('P5', 'Hoàn thiện (Biểu 01)'), ('Q5', 'Thu thập Đơn đăng ký'),
                          ('R5', 'Hoàn thiện Đơn đăng ký'), ('S5', 'Đã cấp GCN'), ('T5', 'Đơn đăng ký')):
            _dau_bang(ws_tong, vung, chu)
        for c, w in zip('OPQRST', (9.4, 10.4, 10.1, 10.4, 12.1, 12.6)):
            ws_tong.column_dimensions[c].width = w
    ws_tong['F3'].value, ws_tong['O3'].value = TIEU_DE_TRONG, TIEU_DE_NGOAI    # O3: file lên khung trước 18/11/2026 mang tên cũ
    for c in 'HI':
        ws_tong.column_dimensions[c].hidden = True
    for k, ten in khop_sheet_tdp(wb.sheetnames)[0].items():
        ws = wb[ten]
        if ws.cell(DONG_NGOAI, 2).value in (None, ''):
            _dong_loai(ws, DONG_NGOAI - DONG_LOAI)
        ws.cell(DONG_NGOAI, 2).value = LOAI_DAT[-1][1]
        _cong_thuc_tong_thon(ws)
        r = dong.get(k)
        if r is None:
            continue
        o_thon = _tham_chieu(ten, '')[1:]                            # 'tên sheet'!
        ws_tong.cell(r, 5).value = f'={o_thon}C{DONG_TONG}'
        ws_tong.cell(r, SO_COT_GOC).value = f'={o_thon}J{DONG_TONG}'
        for c, cot in O_THON_TRONG_TONG.items():
            ws_tong.cell(r, c).value = f'={o_thon}{cot}{DONG_TONG}-{o_thon}{cot}{DONG_NGOAI}'
        for c, cot in O_NGOAI_TRONG_TONG.items():
            _o(ws_tong, (r, c), f'={o_thon}{cot}{DONG_NGOAI}', dinh_dang=DD_SO)
    if dong_tong:
        for c in O_NGOAI_TRONG_TONG:
            cot = get_column_letter(c)
            _o(ws_tong, (dong_tong, c), f'=SUM({cot}{DONG_THON}:{cot}{dong_tong - 1})', dam=True, dinh_dang=DD_SO)
        # Dòng TỔNG CỘNG không cộng trùng thửa ở tờ chung (18/11/2026): Tổng phân khai = số thửa của danh sách đã về ít nhất một thôn
        # (số của lượt chạy, không phải công thức); Còn phải làm = số đó − đã bàn giao trong danh sách (L, M mỗi thửa chỉ một thôn)
        if thong_ke:
            ws_tong.cell(dong_tong, 5).value = thong_ke['thua'] - thong_ke['chua_gan']
        ws_tong.cell(dong_tong, SO_COT_GOC).value = f'=E{dong_tong}-L{dong_tong}-M{dong_tong}'
    o = _o_ghi_chu(ws_tong) if thong_ke else None
    if o is not None:
        vung = f'A{o.row}:{get_column_letter(SO_COT_GOC)}{o.row}'
        if vung not in {str(v) for v in ws_tong.merged_cells.ranges}:
            ws_tong.merge_cells(vung)
        _o(ws_tong, (o.row, 1), f'{TIEN_TO_GHI_CHU} {cau_phan_khai(thong_ke)}', canh='left', doc='top', xuong_dong=True, vien=False)
        ws_tong.row_dimensions[o.row].height = 90


def dien_ky_tu_dong(wb, ngay):
    """Kỳ theo dõi chưa ai nhập tay (ô A2 của TỔNG HỢP trống, hoặc còn là chữ lượt trước tự ghi) → "đến dd/mm/yyyy" theo ngày của lượt
    chạy; chữ người dùng nhập giữ nguyên."""
    ky = str(_sheet_tong(wb)['A2'].value or '').removeprefix(TIEN_TO_KY).strip()
    if not ky or MAU_KY_TU_DONG.fullmatch(ky):
        ghi_ky(wb, f'đến {ngay:%d/%m/%Y}')


def dien_bao_cao(wb, ngay, so_lieu, tu_dem_cu=None, thong_ke=None):
    """Điền số hôm nay cho các sheet trong so_lieu (kết quả so_lieu_hien_tai()['tdp']); số nhập tay không đụng (H, I tự đếm theo
    dien_sheet_thon; tu_dem_cu = "tu_dem" của bao_cao_ngay.json lượt trước {tên sheet: {mã loại: [H, I]}}); sheet TỔNG HỢP: khung và
    dòng ghi chú theo cap_nhat_khung (thong_ke = so_lieu_hien_tai()['phan_khai']), kỳ theo dõi chưa nhập tay thì dien_ky_tu_dong.
    → {'ngay', 'tdp': {tên sheet: {'tdp', 'thua', 'ho_so', 'loai', 'doi'}}, 'tu_dem': {tên sheet: {mã loại: [H, I]}}, 'canh_bao'}."""
    kq = {'ngay': ngay.isoformat(), 'tdp': {}, 'tu_dem': {}, 'canh_bao': []}
    for ten, s in so_lieu.items():
        kq['tu_dem'][ten] = {}
        kq['tdp'][ten] = {**s, 'doi': dien_sheet_thon(wb[ten], ngay, s['loai'], (tu_dem_cu or {}).get(ten), kq['tu_dem'][ten])}
    cap_nhat_khung(wb, thong_ke)
    dien_ky_tu_dong(wb, ngay)
    wb.calculation.fullCalcOnLoad = True        # openpyxl không tính công thức: Excel tính lại khi mở
    return kq


# ---------------------------------------------------------------- hai sheet tờ bản đồ thôn cũ / quy đổi tờ (17/11/2026)
def nhom_thon_cu(thon, to_thon, thon_cu, quy_doi):
    """Dòng của sheet TỜ BẢN ĐỒ THÔN CŨ: mỗi thôn của `thon` một NHÓM, mỗi thôn cũ gộp vào một dòng [thôn, tờ hiện hành của thôn, thôn
    cũ, xã cũ, tờ của thôn cũ theo số của xã cũ, tờ hiện hành tương ứng]. to_thon = config.doc_to_thon, thon_cu = config.doc_thon_cu,
    quy_doi = config.quy_doi_to. Xã cũ của thôn cũ theo tien_do.old_commune_for_old_hamlet (như cột Tờ 3 cấp của trang Tiến độ); tờ hiện hành
    tương ứng = tờ của thôn cũ + số cộng của xã cũ đó. Thôn chưa khai tờ / chưa khai thôn cũ → CHUA_KHAI ở cột ấy."""
    TD = _tien_do()
    to_cua = {config.chuan_tdp(t): ds for t, ds in to_thon.items()}
    cu_cua = {config.chuan_tdp(t): cu for t, cu in thon_cu.items()}
    out = []
    for t in thon:
        to2 = to_cua.get(config.chuan_tdp(t)) or []
        nhom = []
        for ten, ds in (cu_cua.get(config.chuan_tdp(t)) or {CHUA_KHAI: []}).items():
            xa = TD.old_commune_for_old_hamlet(ds, to2, quy_doi)
            moi = [str(int(x) + xa['cong']) for x in ds if str(x).isdigit() and xa['to_tu'] <= int(x) <= xa['to_den']] if xa else []
            nhom.append([t, config.chuoi_day_to(to2) or CHUA_KHAI, ten, xa['ten'] if xa else '', config.chuoi_day_to(ds),
                         config.chuoi_day_to(moi)])
        out.append(nhom)
    return out


def nhom_quy_doi(quy_doi):
    """Dòng của sheet QUY ĐỔI TỜ BẢN ĐỒ từ bảng quy đổi của địa bàn (config.quy_doi_to — kiểu "xa_cu": mỗi xã cũ một khoảng; kiểu
    "mac_dinh": các khoảng chung cho cả địa bàn): [xã cũ, tờ theo xã cũ, cộng thêm, tờ hiện hành, tờ đã đánh lại số thửa]. Chưa có bảng
    → một dòng CHUA_KHAI."""
    def khoang(a, b):
        return str(a) if a == b else f'{a}-{b}'
    quy_doi = quy_doi or {}
    muc = [(x.get('ten') or '', x) for x in quy_doi.get('xa_cu') or []] or [('(cả địa bàn)', x) for x in quy_doi.get('mac_dinh') or []]
    return [[[ten, khoang(x['to_tu'], x['to_den']), x['cong'], khoang(x['to_tu'] + x['cong'], x['to_den'] + x['cong']),
              config.chuoi_day_to([str(t) for t in x.get('to_doi_thua') or []])]] for ten, x in muc] or [[[CHUA_KHAI, '', '', '', '']]]


def _sheet_phu(wb, ten, tieu_de, chu_thich, cot, nhom, so_cot_gop=0):
    """Dựng lại sheet `ten` ở cuối file (sheet cũ cùng tên bị xóa): A1 tiêu đề, A2 chú thích, dòng DONG_COT_PHU tên cột — cot = [(tên,
    độ rộng)], thêm cột STT ở đầu — rồi các NHÓM dòng của `nhom`; mỗi nhóm một STT, STT và so_cot_gop cột đầu gộp ô dọc cả nhóm."""
    if ten in wb.sheetnames:
        del wb[ten]
    ws = wb.create_sheet(ten)
    cot = [('STT', 5), *cot]
    for r, chu, dam in ((1, tieu_de, True), (2, chu_thich, False)):
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=len(cot))
        _o(ws, (r, 1), chu, dam=dam, canh='left', xuong_dong=True, vien=False)
    ws.row_dimensions[2].height = 33
    for c, (chu, rong) in enumerate(cot, 1):
        _o(ws, (DONG_COT_PHU, c), chu, dam=True, nen=MAU_DAU_BANG, canh='center', xuong_dong=True)
        ws.column_dimensions[get_column_letter(c)].width = rong
    r = DONG_COT_PHU + 1
    for i, dong in enumerate(nhom, 1):
        for j, d in enumerate(dong):
            for c, v in enumerate((i, *d), 1):
                _o(ws, (r + j, c), v if j == 0 or c > so_cot_gop + 1 else None, canh='center' if c == 1 else 'left', xuong_dong=True,
                   chu=True)
        if len(dong) > 1:
            for c in range(1, so_cot_gop + 2):
                ws.merge_cells(start_row=r, start_column=c, end_row=r + len(dong) - 1, end_column=c)
        r += len(dong)
    ws.freeze_panes = ws.cell(DONG_COT_PHU + 1, 1)
    _trang_in(ws)


def dung_sheet_dia_ban(wb, thon, to_thon, thon_cu, quy_doi):
    """Dựng lại hai sheet cuối file từ cấu hình địa bàn (mỗi lượt ghi báo cáo): SHEET_THON_CU (nhom_thon_cu) và SHEET_QUY_DOI
    (nhom_quy_doi). Các sheet khác không đụng."""
    co_cu = any(thon_cu.values())
    _sheet_phu(wb, SHEET_THON_CU, 'TỜ BẢN ĐỒ CỦA THÔN VÀ THÔN CŨ GỘP VÀO',
               'Tờ hiện hành: số tờ bản đồ địa chính đang dùng (2 cấp) — Tổng phân khai của thôn đếm thửa theo các tờ này. Tờ của thôn cũ: '
               'số tờ theo xã cũ, trước quy đổi (3 cấp); bảng quy đổi ở sheet ' + SHEET_QUY_DOI + '.'
               + ('' if co_cu else ' Địa bàn chưa khai thôn cũ gộp vào thôn.'),
               [('Thôn / TDP', 16), ('Tờ hiện hành của thôn (2 cấp)', 42), ('Thôn cũ gộp vào', 22), ('Xã cũ', 12),
                ('Tờ của thôn cũ (số tờ xã cũ, 3 cấp)', 36), ('Tờ hiện hành tương ứng (sau quy đổi)', 36)],
               nhom_thon_cu(thon, to_thon, thon_cu, quy_doi), so_cot_gop=2)
    thon_xa = (quy_doi or {}).get('thon_xa_cu') or {}
    _sheet_phu(wb, SHEET_QUY_DOI, 'BẢNG QUY ĐỔI TỜ BẢN ĐỒ: TỜ THEO XÃ CŨ (3 CẤP) → TỜ HIỆN HÀNH (2 CẤP)',
               'Tờ hiện hành = tờ theo xã cũ + số cộng thêm; tờ ngoài khoảng của xã cũ giữ nguyên số.'
               + (' Xã cũ mặc định của thôn: ' + ', '.join(f'{t} → {x}' for t, x in thon_xa.items()) + '.' if thon_xa else ''),
               [('Xã cũ', 18), ('Tờ theo xã cũ (3 cấp)', 20), ('Cộng thêm', 12), ('Tờ hiện hành (2 cấp)', 20),
                ('Tờ đã đánh lại số thửa (số hiện hành)', 40)], nhom_quy_doi(quy_doi))
    wb.active = 0


def nhom_luu_y(tk, bo_qua=()):
    """Dòng của sheet LƯU Ý từ thống kê của so_lieu_thon (thong_ke) và các thôn bị bỏ qua: mỗi lưu ý một NHÓM [lưu ý, số thửa, giải
    thích]; lưu ý tờ chưa gán thôn kèm mỗi tờ một dòng ["Tờ N", số thửa, '']; lưu ý thửa chưa khớp danh sách kèm mỗi lý do có thửa một
    dòng (LY_DO_CHUA_KHOP). Không có gì → một dòng "Không có lưu ý"."""
    out = []
    if tk.get('chua_gan'):
        to = tk.get('to_chua_gan') or {}
        out.append([['Thửa ở tờ chưa gán thôn', tk['chua_gan'],
                     f'Tờ {config.chuoi_day_to(list(to))} chưa gán cho thôn nào nên thửa ở các tờ này không tính vào Tổng phân khai của thôn '
                     f'nào và không nằm trong dòng TỔNG CỘNG. Cách xử lý: {config.cau_khai_dia_ban("to")} rồi cập nhật lại báo cáo.'],
                    *[[f'Tờ {t}', n, ''] for t, n in to.items()]])
    if tk.get('chung'):
        out.append([['Thửa ở tờ chung của nhiều thôn', tk['chung'],
                     f'Tính cho mọi thôn có tờ đó (như Bước 1 chế độ Tách theo thôn): cộng Tổng phân khai các thôn ra '
                     f'{_so_viet(tk["tinh"])}, dòng TỔNG CỘNG ghi số thửa không trùng {_so_viet(tk["thua"] - tk["chua_gan"])}.']])
    if tk.get('ngoai'):
        ly_do = tk.get('ly_do_chua_khop') or {}
        out.append([['Thửa trên hồ sơ chưa khớp danh sách phân khai', tk['ngoai'],
                     f'Hồ sơ đã thu nhưng thửa chưa khớp được với danh sách phân loại Bước 1 — chưa chắc nằm ngoài phân khai, xem ba lý do '
                     f'bên dưới. Tính riêng ở dòng / khối {TIEU_DE_NGOAI}, không tính vào Còn phải làm.'],
                    *[[nhan, ly_do[ma], giai_thich] for ma, (nhan, giai_thich) in LY_DO_CHUA_KHOP.items() if ly_do.get(ma)]])
    if tk.get('don_quy_doi'):
        out.append([['Thửa trên đơn ghi số tờ theo xã cũ — đã quy đổi', tk['don_quy_doi'],
                     'Ô tờ của đơn (cột T) ghi số tờ theo bản đồ xã cũ; quy đổi theo bảng quy đổi tờ của địa bàn ra đúng một thửa của '
                     'danh sách phân loại thuộc thôn đã thu đơn nên đã tính là khớp. Nên sửa ô T, U ở trang Rà soát OCR về số tờ / thửa '
                     'hiện hành.']])
    if tk.get('khong_thon'):
        out.append([['Thửa trên hồ sơ không xác định được thôn', tk['khong_thon'],
                     'Tờ chưa gán thôn và phiên OCR không mang tên thôn: không tính vào báo cáo.']])
    if bo_qua:
        out.append([['Thôn chưa có số liệu', '', ', '.join(bo_qua) + ' — chưa có thửa của danh sách phân loại lẫn hồ sơ đã thu: sheet '
                                                                    'của thôn giữ nguyên.']])
    return out or [[['Không có lưu ý', '', '']]]


def dung_sheet_luu_y(wb, ngay, thong_ke, bo_qua=()):
    """Dựng lại sheet LƯU Ý (cuối file) của lượt chạy ngày `ngay` — nhom_luu_y; các sheet khác không đụng."""
    _sheet_phu(wb, SHEET_LUU_Y, 'LƯU Ý KHI ĐỌC BÁO CÁO',
               f'Ghi lại mỗi lượt cập nhật — lượt gần nhất: {ngay:%d/%m/%Y}. Dòng "Tờ …" dưới một lưu ý là số thửa của từng tờ.',
               [('Lưu ý', 40), ('Số thửa', 12), ('Giải thích', 110)], nhom_luu_y(thong_ke, bo_qua))
    wb.active = 0


def ghi_nhap_tay(wb, thon, phan_khai, ban_giao, ngay):
    """Số nhập tay của một thôn: phan_khai (2026, 2027) → TỔNG HỢP C, D; ban_giao {mã loại: (đã cấp GCN, đơn đăng ký)} → sheet thôn H, I:
    số → số nhập tay (nền MAU_NHAP); None → không nhập tay: ô đang tự đếm (nền MAU_TU) giữ nguyên, ô đang có số tay thì xóa (lượt chạy
    sau tự đếm từ sổ bàn giao). Dòng có số bàn giao đổi → K = ngay. Thôn không có trong file → ValueError."""
    khop, _ = khop_sheet_tdp(wb.sheetnames)
    ws_tong = _sheet_tong(wb)
    r = dong_tong_hop(ws_tong).get(khoa_tdp(thon))
    if r is None or khoa_tdp(thon) not in khop:
        raise ValueError(f'thôn "{thon}" không có trong file báo cáo')
    for c, v in zip(COT_PHAN_KHAI, phan_khai):
        ws_tong.cell(r, c).value = v
    ws = wb[khop[khoa_tdp(thon)]]
    for i, (ma, _) in enumerate(LOAI_DAT):
        if ma not in ban_giao:
            continue
        dong = DONG_LOAI + i
        cu = [_so_tay(ws.cell(dong, c).value) for c in COT_TAY.values()]
        for c, v in zip(COT_TAY.values(), ban_giao[ma]):
            o = ws.cell(dong, c)
            if v is not None:
                o.value = v
                _nen(o, MAU_NHAP)
            elif not la_tu_dem(o):
                o.value = None
        if cu != [_so_tay(ws.cell(dong, c).value) for c in COT_TAY.values()]:
            _dat_ngay(ws, dong, ngay)
    wb.calculation.fullCalcOnLoad = True


def ghi_ky(wb, ky):
    """Ô A2 của TỔNG HỢP: "Kỳ theo dõi: <ky>" (sheet thôn tham chiếu ô này)."""
    _sheet_tong(wb)['A2'].value = f'{TIEN_TO_KY} {" ".join(str(ky or "").split())}'.rstrip()
    wb.calculation.fullCalcOnLoad = True


def _mo_bao_cao(nguon, **kw):
    """openpyxl.load_workbook file báo cáo ngày. File 0 byte / hỏng → ValueError câu tiếng Việt (openpyxl ném zipfile.BadZipFile — không
    phải OSError / ValueError, lọt qua mọi chỗ bắt lỗi của trang và lượt lịch, làm vỡ trang Báo cáo ngày; 10/11/2026)."""
    try:
        return openpyxl.load_workbook(nguon, **kw)
    except zipfile.BadZipFile as e:
        raise ValueError(f'file báo cáo {config.BAO_CAO_NGAY_FILE} hỏng hoặc rỗng (không phải file Excel đọc được) — đóng Excel nếu '
                         'đang mở, hoặc đổi tên / xóa file để chương trình tạo lại theo mẫu') from e


def _doc_sheet_phu(ws):
    """Một sheet dựng bằng _sheet_phu → {'ten' (tên sheet), 'tieu_de', 'chu_thich', 'cot': [tên cột, bỏ STT], 'dong': [[chữ từng ô]]};
    ô gộp dọc lấy giá trị ô đầu vùng gộp, dòng trống bỏ."""
    goc = {(r, c): (v.min_row, v.min_col) for v in ws.merged_cells.ranges if v.min_row > DONG_COT_PHU
           for r in range(v.min_row, v.max_row + 1) for c in range(v.min_col, v.max_col + 1)}
    cot = [str(c.value) for c in ws[DONG_COT_PHU][1:] if c.value not in (None, '')]
    dong = []
    for r in range(DONG_COT_PHU + 1, ws.max_row + 1):
        d = [ws.cell(*goc.get((r, c), (r, c))).value for c in range(2, len(cot) + 2)]
        if any(v not in (None, '') for v in d):
            dong.append(['' if v is None else str(v) for v in d])
    return {'ten': ws.title, 'tieu_de': str(ws['A1'].value or ''), 'chu_thich': str(ws['A2'].value or ''), 'cot': cot, 'dong': dong}


def doc_noi_dung(nd):
    """Nội dung file báo cáo cho trang (openpyxl không tính công thức nên trang tự cộng): {'ky', 'ghi_chu' (dòng ghi chú cách tính Tổng
    phân khai dưới bảng TỔNG HỢP, bỏ chữ "Ghi chú:"; chưa có → ''), 'tong_phan_khai' (ô Tổng phân khai của dòng TỔNG CỘNG khi là số —
    số thửa không trùng của lượt chạy gần nhất; còn là công thức / trống → None, trang tự cộng các thôn), 'thon': [{'thon', 'phan_khai': (2026, 2027) — None khi chưa nhập,
    'dong': [{'ma', 'nhan', 'tong', 'thu_gcn', 'hoan_gcn', 'thu_don', 'hoan_don', 'giao_gcn', 'giao_don' (None khi trống), 'ngay' (date
    | None), 'giao_tu' [H, I là số tự đếm từ sổ bàn giao — nền MAU_TU]}]}] theo thứ tự sheet, 'bang_phu': [_doc_sheet_phu của sheet tờ
    bản đồ thôn cũ, quy đổi tờ — sheet nào file chưa có thì không có mục]}. nd: bytes của file."""
    wb = _mo_bao_cao(io.BytesIO(nd))
    ws_tong = _sheet_tong(wb)
    ky = str(ws_tong['A2'].value or '')
    ky = ky[len(TIEN_TO_KY):].strip() if ky.startswith(TIEN_TO_KY) else ky.strip()
    dong_cua = dong_tong_hop(ws_tong)
    o_gc, dong_tong = _o_ghi_chu(ws_tong), _dong_tong_cong(ws_tong)
    out = {'ky': ky, 'ghi_chu': str(o_gc.value or '')[len(TIEN_TO_GHI_CHU):].strip() if o_gc is not None else '', 'thon': [],
           'tong_phan_khai': _so_tay(ws_tong.cell(dong_tong, 5).value) if dong_tong else None,
           'bang_phu': [_doc_sheet_phu(wb[s]) for s in SHEET_PHU if s in wb.sheetnames]}
    for k, ten in khop_sheet_tdp(wb.sheetnames)[0].items():
        ws, r = wb[ten], dong_cua.get(k)
        pk = tuple(_so_tay(ws_tong.cell(r, c).value) for c in COT_PHAN_KHAI) if r else (None, None)
        dong = []
        for i, (ma, nhan) in enumerate(LOAI_DAT):
            d = DONG_LOAI + i
            dong.append({'ma': ma, 'nhan': nhan, **{k2: _so(ws.cell(d, c).value) for k2, c in COT_MAY.items()},
                         **{k2: _so_tay(ws.cell(d, c).value) for k2, c in COT_TAY.items()}, 'ngay': _ngay(ws.cell(d, COT_NGAY).value),
                         'giao_tu': [la_tu_dem(ws.cell(d, c)) and ws.cell(d, c).value is not None for c in COT_TAY.values()]})
        out['thon'].append({'thon': ten, 'phan_khai': pk, 'dong': dong})
    return out


# ---------------------------------------------------------------- nguồn số liệu (chế độ máy)
class NguonMay:
    """Dữ liệu trong data/<địa bàn>/ trên máy."""

    def __init__(self, dia_ban, root=None):
        self.dia_ban = dia_ban
        self.d = config.duong_dan(root or config.DATA_ROOT, dia_ban, root_mau=config.MAU_ROOT)
        self.tep = self.d['BAO_CAO_NGAY_PATH']

    def mo_ta(self):
        return f'data/{self.dia_ban}/bao_cao_ngay/{config.BAO_CAO_NGAY_FILE}'

    def ten(self):
        return config.ten_co_dau(self.dia_ban)[1]

    def danh_sach_thon(self):
        """Thôn / TDP của thon.json; chưa khai thì tên các sheet của file báo cáo đã có."""
        thon = config.doc_thon(self.d['THON_PATH'])
        if not thon and self.co_bao_cao():
            wb = _mo_bao_cao(self.tep, read_only=True)
            try:
                thon = list(khop_sheet_tdp(wb.sheetnames)[0].values())
            finally:
                wb.close()
        return thon

    def to_thon(self):
        return config.doc_to_thon(self.d['THON_PATH'])

    def thon_cu(self):
        """{thôn: {thôn cũ: [tờ theo số của xã cũ]}} của thon.json."""
        return config.doc_thon_cu(self.d['THON_PATH'])

    def quy_doi_to(self):
        """Bảng quy đổi tờ của địa bàn (config.quy_doi_to); không có → None."""
        return config.quy_doi_to(self.dia_ban, self.d['DIA_BAN_PATH'])

    def phien_buoc1(self):
        """[(tên TDP / thôn của phiên, mã phiên, mốc, file PHAN_LOAI_DAT)] — phiên Bước 1 mới nhất (theo lúc chạy) của từng TDP."""
        out, d = {}, self.d['DOT_DIR']
        if not d.exists():
            return []
        for p in sorted(d.iterdir()):
            if not p.is_dir():
                continue
            td = config.thu_muc_dot(p.name, d)
            f = td['PHAN_LOAI'] / config.PHAN_LOAI_FILE
            if not f.exists():
                continue
            try:
                log = json.loads((td['PHAN_LOAI'] / 'phan_loai.json').read_text(encoding='utf-8'))
            except (OSError, ValueError):
                log = {}
            tdp = str(log.get('tdp') or '')
            if not tdp:
                files = log.get('doc_file') or []
                tdp = config.tdp_tu_ten_file(files[0].get('file', '')) if files else ''
            moc = str(log.get('thoi_gian') or datetime.fromtimestamp(f.stat().st_mtime).isoformat())
            k = khoa_tdp(tdp) or p.name
            if k not in out or moc > out[k][2]:
                out[k] = (tdp, p.name, moc, f)
        return list(out.values())

    def thua_buoc1(self, nhat_ky):
        """[(tên TDP / thôn của phiên Bước 1, {Mã tờ-thửa: …} như tien_do.classification_counts parcels=)] — mỗi TDP phiên mới nhất (phien_buoc1),
        nhat_ky = doc_nhat_ky() phủ lên hai ô chủ; file không đọc được thì bỏ phiên đó."""
        TD, out = _tien_do(), []
        for tdp, _, _, f in self.phien_buoc1():
            thua = {}
            if TD.classification_counts(f, nhat_ky, thua) is not None:
                out.append((tdp, thua))
        return out

    def doc_nhat_ky(self):
        """Quy chủ trên bản đồ (05/11/2026): giá trị mới nhất theo thửa trong ban_do/nhat_ky_quy_chu.xlsx; file hỏng → ValueError."""
        import quy_chu
        return quy_chu.moi_nhat(quy_chu.doc_nhat_ky(self.d['BAN_DO_NHAT_KY']))

    def ho_so_ra_soat(self):
        """Thửa trên hồ sơ đã thu, theo bảng rà soát của mọi phiên OCR (dot/<mã>/ra_soat.xlsx, sheet Rà soát) → [{'don' (dòng đơn ĐKĐĐ —
        ocr/don_dkdd.is_ddk_row), 'ma' (Mã tờ-thửa BĐĐC: GCN theo V/W, đơn theo T/U — cùng quy tắc Bước 5 ghi sổ; thiếu → ''), 'to' (tờ
        BĐĐC), 'thon' (đơn vị của phiên), 'loai' (mã loại đất 1), 'kiem' (mọi dòng đã "Đã kiểm"), 'ho_so' (mã hồ sơ — đối chiếu sổ bàn
        giao)}]. Mỗi (mã hồ sơ, tờ, thửa ghi trên giấy)
        một mục — một GCN nhiều người là nhiều dòng cùng thửa, hồ sơ không đọc được tờ / thửa tính một mục; cùng hồ sơ ở hai phiên tính
        một lần (đã kiểm xong ở một phiên là đủ). Dòng "Loại bỏ" không tính. Bảng không đọc được / thiếu cột → bỏ qua bảng đó."""
        return gop_ho_so(self._dong_ra_soat())

    def _dong_ra_soat(self):
        """Dòng của sheet Rà soát của mọi phiên OCR, theo tên phiên rồi thứ tự dòng → (mã phiên, thôn của phiên, {cột của COT_HO_SO: chữ})."""
        TD = _tien_do()
        d = self.d['DOT_DIR']
        for p in sorted(d.iterdir()) if d.exists() else []:
            try:
                td = config.thu_muc_dot(p.name, d)
            except ValueError:
                continue
            if not p.is_dir() or not td['RA_SOAT'].is_file():
                continue
            try:
                wb = openpyxl.load_workbook(td['RA_SOAT'], read_only=True, data_only=True)
            except TD.XLSX_ERRORS:
                continue
            thon = TD._session_unit(p.name, TD._json(td['TONG_KET']), TD._json(td['MANIFEST']))
            try:
                if TD.REVIEW_SHEET not in wb.sheetnames:
                    continue
                rows = wb[TD.REVIEW_SHEET].iter_rows(values_only=True)
                hdr = [config.nfc(str(h)) if h is not None else '' for h in next(rows, ())]
                vt = {k: next((i for i, h in enumerate(hdr) if h == ten or h.startswith(ten + ' · ')), None)
                      for k, ten in (('ma', 'Mã hồ sơ'), ('tt', TD.STATUS_COLUMN), *((c, c) for c in COT_HO_SO[2:]))}
                if vt['tt'] is None:
                    continue
                for r in rows:
                    if all(v in (None, '') for v in r):
                        continue
                    yield p.name, thon, {k: r[j] for k, j in vt.items() if j is not None and j < len(r)}
            finally:
                wb.close()

    def so_ban_giao(self):
        """Khóa mã hồ sơ (config.khoa_ma_ho_so) có trong sổ bàn giao của địa bàn (ban_giao.py, 14/11/2026); chưa có sổ (địa bàn chưa
        đánh dấu bàn giao lần nào) → None: H, I không tự đếm, như trước khi có sổ. Sổ hỏng → ValueError (câu của ban_giao.read_entries)."""
        import ban_giao
        p = ban_giao.ledger_path(self.d)
        return set(ban_giao.latest_by_record(ban_giao.read_entries(p))) if p.exists() else None

    def co_bao_cao(self):
        return self.tep.exists()

    def doc_bao_cao(self):
        return self.tep.read_bytes()

    def tao_bao_cao(self, thon):
        """Dựng file báo cáo trắng theo mẫu (tao_mau) cho `thon`, kèm hai sheet tờ bản đồ thôn cũ / quy đổi tờ. → danh sách thôn."""
        wb = tao_mau(self.ten(), thon, config.cap_xa(self.dia_ban))
        dung_sheet_dia_ban(wb, thon, self.hamlet_sheets(), self.thon_cu(), self.quy_doi_to())
        self.tep.parent.mkdir(parents=True, exist_ok=True)
        self.luu(wb)
        return thon

    def sua(self, ham):
        """Mở file báo cáo, gọi ham(workbook) rồi ghi lại (số nhập tay từ trang)."""
        wb = _mo_bao_cao(io.BytesIO(self.doc_bao_cao()))
        ham(wb)
        self.luu(wb)

    def luu(self, wb):
        """Ghi workbook vào file báo cáo (qua file tạm; file đang mở trong Excel → PermissionError). → bytes đã ghi."""
        buf = io.BytesIO()
        wb.save(buf)
        self._ghi(self.tep, buf.getvalue())
        return buf.getvalue()

    @staticmethod
    def _ghi(f, nd):
        # Tên tạm theo tiến trình: lượt lịch (--lich) và nút Cập nhật hôm nay chạy cùng lúc thì mỗi bên đổi tên file tạm của mình —
        # trước 29/10/2026 tên chung, bên sau FileNotFoundError, trang báo 'có lỗi (mã 1)' dù file đã ghi (rà soát T4-107)
        tam = f.with_name(f'{f.stem}.{os.getpid()}.tmp')
        tam.write_bytes(nd)
        try:
            os.replace(tam, f)                  # file đang mở trong Excel → PermissionError
        except PermissionError:
            tam.unlink(missing_ok=True)
            raise

    def ghi_tom_tat(self, tom_tat):
        self._ghi(self.tep.parent / TEN_TOM_TAT, json.dumps(tom_tat, ensure_ascii=False, indent=1).encode('utf-8'))

    def doc_tom_tat(self):
        """Tóm tắt lần cập nhật gần nhất; None khi chưa có file hoặc file của mẫu cũ (phien_ban khác). File có mà không đọc được (cụt,
        hỏng) → ValueError để trang báo đúng nguyên nhân, không coi là "chưa cập nhật lần nào" (rà soát T2-207)."""
        f = self.tep.parent / TEN_TOM_TAT
        if not f.exists():
            return None
        try:
            tt = json.loads(f.read_text(encoding='utf-8'))
        except (OSError, ValueError) as e:
            raise ValueError(f'không đọc được {TEN_TOM_TAT} ({type(e).__name__}: {e})') from e
        return tt if isinstance(tt, dict) and tt.get('phien_ban') == PHIEN_BAN else None


# ---------------------------------------------------------------- tính và điền
COT_HO_SO = ('ma', 'tt', 'C', 'T', 'U', 'V', 'W', 'Z')      # của một dòng rà soát: Mã hồ sơ, Trạng thái rà soát, rồi các cột báo cáo


def gop_ho_so(cac_dong):
    """Phần gộp của NguonMay.ho_so_ra_soat từ dòng rà soát ĐÃ ĐỌC — cac_dong = [(mã phiên, thôn của phiên, {cột của COT_HO_SO: giá trị
    ô (thiếu / None = trống)})] theo thứ tự phiên rồi thứ tự dòng của bảng. Máy chủ trung tâm gộp bảng ra_soat_dong bằng chính hàm này
    (trung_tam/routers/tien_do_bao_cao_ngay.py)."""
    from ocr import don_dkdd                    # nạp ở đây: kéo theo pypdf, lệnh --cai-lich / --go-lich không cần
    TD = _tien_do()
    out = {}
    for phien, thon, r in cac_dong:
        def o(k):
            return '' if r.get(k) is None else config.nfc(str(r[k])).strip()
        if o('tt') == TD.EXCLUDED:
            continue
        don = don_dkdd.is_ddk_row({'C': o('C'), '_ma_ho_so': o('ma')})
        t, u = config.chuan_to(o('T')), config.chuan_to(o('U'))
        to, thua = (t, u) if don else (config.chuan_to(o('V')), config.chuan_to(o('W')))
        m = out.setdefault((phien, don, o('ma'), t or to, u or thua),
                           {'don': don, 'ma': '', 'to': '', 'thon': thon, 'loai': '', 'kiem': True, 'ho_so': o('ma')})
        m['ma'] = m['ma'] or (f'{to}_{thua}' if to and thua else '')
        m['to'], m['loai'] = m['to'] or to, m['loai'] or o('Z')
        m['kiem'] = m['kiem'] and o('tt') == TD.CHECKED
    gop = {}
    for (_, *k), m in out.items():
        g = gop.setdefault(tuple(k), m)
        if g is not m:
            g['kiem'] = g['kiem'] or m['kiem']
            for c in ('ma', 'to', 'loai'):
                g[c] = g[c] or m[c]
    return list(gop.values())


def _to_cua(ma):
    return config.chuan_to(ma.split('_', 1)[0]) if '_' in ma else config.chuan_to(ma)


def loai_cua(b):
    """Mã loại đất (LOAI_DAT) của một thửa Bước 1 (tien_do.classification_counts parcels=): Đất ở / Đất nông nghiệp theo sheet có chủ / chưa có chủ;
    Đất UBND + Đất khác gộp, đã có tên chủ → 'khac_co', chưa → 'khac_khong' (người dùng chốt 12/11/2026)."""
    if b.get('nhom') == 'Đất ở':
        return 'o_khong' if b['can'] else 'o_co'
    if b.get('nhom') == 'Đất nông nghiệp':
        return 'nn_khong' if b['can'] else 'nn_co'
    return 'khac_co' if b['quy'] else 'khac_khong'


def khoang_quy_doi(bang):
    """Bảng quy đổi tờ của địa bàn (config.quy_doi_to) → [(tờ từ, tờ đến, số cộng)] các khoảng có cộng thêm (khoảng cộng 0 là tờ đã
    đúng số hiện hành, đã so thẳng); không có bảng → []."""
    out = []
    for m in [*((bang or {}).get('mac_dinh') or []), *((bang or {}).get('xa_cu') or [])]:
        try:
            tu, den, cong = int(m['to_tu']), int(m['to_den']), int(m.get('cong') or 0)
        except (KeyError, TypeError, ValueError):
            continue
        if cong:
            out.append((tu, den, cong))
    return out


def to_don_quy_doi(ma, khoang, b1, k):
    """Mã tờ-thửa của danh sách mà thửa `ma` trên ĐƠN ứng với khi số tờ trên đơn là số tờ xã cũ (20/11/2026 — người dùng: "sao đơn dkdd
    khớp nhiều mà nó lại không nằm trong danh sách phân khai"; đơn Chợ Sa ghi tờ theo bản đồ Đan Hội cũ: tờ 60 thửa 31 của Vũ Trí Hữu là
    thửa 236_31 của danh sách): thử mọi khoảng của bảng quy đổi tờ chứa số tờ đó, chỉ nhận khi ra ĐÚNG MỘT thửa của danh sách thuộc thôn
    `k` (khóa chuan_tdp của thôn đã thu đơn) — không có / nhiều ứng viên → None (giữ lý do chưa khớp như cũ)."""
    to, _, thua = (ma or '').partition('_')
    if not to.isdigit() or not thua:
        return None
    ung = {m2 for tu, den, cong in khoang if tu <= int(to) <= den
           for m2 in [f'{config.chuan_to(int(to) + cong)}_{thua}'] if m2 in b1 and k in b1[m2][0]}
    return ung.pop() if len(ung) == 1 else None


def so_lieu_thon(ng, thon, thong_ke=None):
    """Số liệu lũy kế hôm nay của từng thôn trong `thon` → ({khóa chuan_tdp: {'tdp', 'thua' (số thửa Bước 1), 'ho_so' (số thửa trên hồ
    sơ đã thu), 'loai': {mã loại: {'tong', 'thu_gcn', 'hoan_gcn', 'thu_don', 'hoan_don'}}}}, cảnh báo). Tổng phải làm (= Tổng phân khai
    của thôn): thửa Bước 1 thuộc thôn theo tờ bản đồ (thon.json "to_ban_do") đúng quy tắc Bước 1 Tách theo thôn — config.thon_cua_thua:
    tờ chung tính cho mọi thôn có tờ đó, thôn cũ tách tính cho mọi thôn mới khai nó; thửa của phiên Bước 1 mang tên thôn mà tờ chưa gán
    thì về thôn đó; còn lại không tính, có cảnh báo. thong_ke (dict, tùy chọn) nhận {'thua': thửa của danh sách, 'tinh': cộng các thôn,
    'chung': thửa tính cho từ hai thôn, 'chua_gan': thửa không tính cho thôn nào, 'ngoai': thửa trên hồ sơ đã thu (đã về một thôn)
    chưa khớp danh sách, 'to_chua_gan': {tờ chưa gán thôn: số thửa} theo số tờ, 'khong_thon': thửa trên hồ sơ không xác định được
    thôn, 'ly_do_chua_khop': {mã của LY_DO_CHUA_KHOP: số thửa} — vì sao 'ngoai' thửa đó chưa khớp, 'don_quy_doi': thửa trên đơn ghi
    số tờ xã cũ đã khớp nhờ quy đổi tờ (to_don_quy_doi)} — cho dòng ghi chú (cau_phan_khai)
    và sheet LƯU Ý (nhom_luu_y). Thu thập / hoàn thiện / đã bàn giao: thửa trên hồ sơ (NguonMay.ho_so_ra_soat), mỗi thửa MỘT thôn —
    thôn của PHIÊN OCR đã thu hồ sơ (18/11/2026: trước đó gán theo số tờ nên Tứ Sơn của Cẩm Lý, chưa quét hồ sơ nào, vẫn có 383
    thửa — số tờ trên giấy nhiều chỗ là số tờ xã cũ, trùng số với tờ hiện hành của thôn khác; nơi thu hồ sơ mới đáng tin). Thửa khớp
    danh sách (cùng Mã tờ-thửa) vào dòng loại đất của danh sách, TRỪ KHI tờ của thửa không thuộc thôn của phiên (không phải tờ chung,
    không qua thôn cũ tách) — khi đó coi là chưa khớp, lý do "thon_khac"; thửa chưa khớp vào dòng MA_NGOAI. Thửa trên ĐƠN (ô T / U
    ghi đúng số trên giấy, chưa quy đổi như cột V / W của hồ sơ GCN) không khớp / khớp tờ của thôn khác mà quy đổi số tờ theo bảng quy
    đổi tờ của địa bàn (xã cũ → tờ hiện hành) ra đúng một thửa của danh sách thuộc thôn của phiên thì tính như thửa đó (20/11/2026,
    to_don_quy_doi). Phiên không mang tên một
    thôn của địa bàn: gán theo tờ như trước (thửa khớp → thôn khai tờ trước; chưa khớp → tờ đã gán thôn; không được thì không tính,
    có cảnh báo). Nhật ký quy chủ
    hỏng → ValueError. `ng` là nguồn dữ liệu: NguonMay (file dưới data/) hoặc nguồn đọc CSDL của máy chủ trung tâm — cần to_thon,
    thon_cu, so_ban_giao, doc_nhat_ky, thua_buoc1, ho_so_ra_soat."""
    to_thon, thon_cu = ng.hamlet_sheets(), ng.thon_cu()
    theo_to, noi_khai = config.thon_theo_to(to_thon), config.thon_cu_theo_thon_moi(to_thon, thon_cu)
    thon_cua = {to: config.chuan_tdp(ds[0]) for to, ds in theo_to.items()}
    canh_bao = []
    try:                                         # sổ bàn giao (14/11/2026): H, I tự đếm; chưa có sổ / sổ hỏng → không đếm, không đụng H, I
        da_giao = ng.so_ban_giao() if hasattr(ng, 'so_ban_giao') else None
    except ValueError as e:
        da_giao = None
        canh_bao.append(f'{e} — cột Đã bàn giao VPĐK lượt này không tự đếm')
    o_trong = dict.fromkeys(COT_MAY, 0) | ({} if da_giao is None else dict.fromkeys(COT_TAY, 0))
    out = {config.chuan_tdp(t): {'tdp': t, 'thua': 0, 'ho_so': 0, 'loai': {ma: dict(o_trong) for ma, _ in LOAI_DAT}} for t in thon}
    nhat_ky = ng.doc_nhat_ky()
    chua_gan, b1 = Counter(), {}                 # b1: Mã tờ-thửa → ([khóa các thôn có thửa — rỗng khi tờ chưa gán], mã loại đất)
    chung = 0
    for tdp, thua in ng.thua_buoc1(nhat_ky):
        k_phien = khoa_tdp(tdp)
        for m, b in thua.items():
            if m in b1:
                continue
            cac = config.thon_cua_thua(theo_to.get(_to_cua(m)) or [], b.get('to3') or '', thon_cu, noi_khai)
            cac = [k for k in dict.fromkeys([config.chuan_tdp(t) for t in cac] or [k_phien]) if k in out]
            b1[m] = (cac, loai_cua(b))
            if not cac:
                chua_gan[_to_cua(m)] += 1
                continue
            chung += len(cac) > 1
            for k in cac:
                out[k]['thua'] += 1
                out[k]['loai'][b1[m][1]]['tong'] += 1
    khong_thon = ngoai = quy_doi = 0
    to_ds, ly_do = {_to_cua(m) for m in b1}, dict.fromkeys(LY_DO_CHUA_KHOP, 0)
    khoang = khoang_quy_doi(ng.quy_doi_to() if hasattr(ng, 'quy_doi_to') else None)
    for h in ng.ho_so_ra_soat():
        cac, loai = b1.get(h['ma'], ((), MA_NGOAI))
        k = config.chuan_tdp(h['thon'])
        if h['don'] and k in out and (loai == MA_NGOAI or cac and k not in cac):
            m2 = to_don_quy_doi(h['ma'], khoang, b1, k)
            if m2:                               # đơn ghi số tờ theo xã cũ (20/11/2026)
                (cac, loai), quy_doi = b1[m2], quy_doi + 1
        ly = None if loai != MA_NGOAI else 'thieu' if not h['ma'] else 'lech_to' if h['to'] not in to_ds else 'lech_thua'
        if k in out:                             # thôn của phiên OCR đã thu hồ sơ (18/11/2026)
            if ly is None and cac and k not in cac:
                loai, ly = MA_NGOAI, 'thon_khac'            # trùng thửa của danh sách ở tờ của thôn khác: chưa coi là khớp
        else:                                    # phiên không mang tên thôn của địa bàn: theo tờ như trước
            k = cac[0] if cac else thon_cua.get(h['to'])
        if k not in out:
            khong_thon += 1
            continue
        if ly:
            ngoai += 1
            ly_do[ly] += 1
        out[k]['ho_so'] += 1
        o, cot = out[k]['loai'][loai], ('thu_don', 'hoan_don') if h['don'] else ('thu_gcn', 'hoan_gcn')
        o[cot[0]] += 1
        o[cot[1]] += h['kiem']
        if da_giao is not None and h.get('ho_so') and config.khoa_ma_ho_so(h['ho_so']) in da_giao:
            o['giao_don' if h['don'] else 'giao_gcn'] += 1
    to = sorted(chua_gan, key=lambda t: (not t.isdigit(), int(t) if t.isdigit() else 0, t))
    if thong_ke is not None:
        thong_ke.update(thua=len(b1), tinh=sum(o['thua'] for o in out.values()), chung=chung, chua_gan=sum(chua_gan.values()), ngoai=ngoai,
                        to_chua_gan={t: chua_gan[t] for t in to}, khong_thon=khong_thon, ly_do_chua_khop=ly_do, don_quy_doi=quy_doi)
    if chua_gan:
        canh_bao.append(f'{sum(chua_gan.values())} thửa ở tờ chưa gán thôn ({config.chuoi_day_to(to)}) không tính cho thôn nào — '
                        f'{config.cau_khai_dia_ban("to")}')
    if khong_thon:
        canh_bao.append(f'{khong_thon} thửa trên hồ sơ đã thu không xác định được thôn (tờ chưa gán thôn, phiên OCR không mang tên thôn) — '
                        'không tính vào báo cáo')
    return out, canh_bao


def so_lieu_hien_tai(ng, cac_sheet):
    """Số liệu hôm nay của từng thôn có sheet trong file báo cáo (cac_sheet = tên các sheet; chưa ghi gì) → {'tdp': {tên sheet: {'tdp',
    'thua', 'ho_so', 'loai'}}, 'bo_qua': [sheet thôn chưa có thửa Bước 1 lẫn hồ sơ], 'canh_bao': [...], 'phan_khai': thống kê cách tính
    Tổng phân khai (thong_ke của so_lieu_thon)}."""
    khop, canh_bao = khop_sheet_tdp(cac_sheet)
    thong_ke = {}
    sl, cb = so_lieu_thon(ng, list(khop.values()), thong_ke)
    out = {'tdp': {}, 'bo_qua': [], 'canh_bao': canh_bao + cb, 'phan_khai': thong_ke}
    for k, ten in khop.items():
        if (sl.get(k) or {}).get('thua') or (sl.get(k) or {}).get('ho_so'):
            out['tdp'][ten] = sl[k]
        else:
            out['bo_qua'].append(ten)
    for t in ng.danh_sach_thon():
        if config.chuan_tdp(t) not in khop:
            out['canh_bao'].append(f'thôn "{t}" chưa có sheet trong file báo cáo — đổi tên file để chương trình tạo lại theo mẫu (số nhập '
                                   'tay phải nhập lại)')
    return out


def kiem_tinh_lai(nd, kq):
    """Tính thử công thức bằng LibreOffice trên bản sao (không thay file báo cáo) → {'engine', 'loi', 'tong': {thôn: {...}}};
    máy không có LibreOffice → engine None."""
    if not config.find_libreoffice():
        return {'engine': None, 'loi': [], 'tong': {}}
    with tempfile.TemporaryDirectory(prefix='gtdd_bao_cao_ngay_') as d:
        src = Path(d) / 'kiem.xlsx'
        src.write_bytes(nd)
        wb = openpyxl.load_workbook(excel_io.convert_with_libreoffice(src, Path(d) / 'ra'), data_only=True)
    loi, tong = [], {}

    def _loi(v):
        return isinstance(v, str) and v.startswith('#')
    for ten in kq['tdp']:
        for r in range(DONG_LOAI, DONG_TONG + 1):
            loi += [f'{ten}!{get_column_letter(c)}{r} = {wb[ten].cell(r, c).value}' for c in range(3, COT_CON + 1)
                    if _loi(wb[ten].cell(r, c).value)]
    ws = _sheet_tong(wb)
    for r in dong_tong_hop(ws).values():
        row = [ws.cell(r, c).value for c in range(1, SO_COT_TONG + 1)]
        tong[config.nfc(str(row[1]))] = {'tong': row[4], 'thu_gcn': row[5], 'hoan_gcn': row[6], 'thu_don': row[9], 'hoan_don': row[10],
                                         'con': row[13]}
        loi += [f'{SHEET_TONG} "{row[1]}": {v}' for v in row[2:] if _loi(v)]
    return {'engine': 'libreoffice', 'loi': loi, 'tong': tong}


def chay(ng, ngay=None, tinh_lai=True, email='', in_ra=print):
    """Một lượt cho một địa bàn: tạo file theo mẫu nếu chưa có → tính số liệu → điền → dựng lại hai sheet tờ bản đồ thôn cũ / quy đổi
    tờ và sheet LƯU Ý → ghi file (+ json) → tính thử. → (mã thoát, kết quả).
    in_ra nhận từng dòng tường thuật (mặc định in ra màn hình; máy chủ trung tâm gom lại để lấy câu ✗ cho người dùng)."""
    ngay = ngay or datetime.now(timezone(timedelta(hours=7))).date()
    if not ng.co_bao_cao():
        thon = ng.danh_sach_thon()
        if not thon:
            in_ra(f'{ERR} Chưa có thôn / TDP nào trong thon.json của địa bàn — {config.cau_khai_dia_ban("thon")} rồi chạy lại')
            return 1, None
        ng.tao_bao_cao(thon)
        in_ra(f'{OK} Đã tạo {ng.description()} theo mẫu: {len(thon)} thôn / TDP ({", ".join(thon)})')
    wb = _mo_bao_cao(ng.tep, read_only=True)
    try:
        cac_sheet = list(wb.sheetnames)
    finally:
        wb.close()
    sl = so_lieu_hien_tai(ng, cac_sheet)        # phần chậm (Bước 1, bảng rà soát) TRƯỚC khi mở file để ghi: số nhập tay lưu từ
    if not sl['tdp']:                           # trang trong lúc đó không bị lượt này ghi đè bằng bản đọc cũ
        in_ra(f'{ERR} Chưa thôn nào có thửa Bước 1 hay hồ sơ đã thu (sheet: {", ".join(sl["bo_qua"][:5])}{"…" if len(sl["bo_qua"]) > 5 else ""})')
        for c in sl['canh_bao']:
            in_ra(f'{WARN} {c}')
        return 1, None
    try:                                        # số H, I lượt trước tự đếm: ô xám còn đúng số đó mới ghi đè (sổ bàn giao, 14/11/2026)
        tu_dem_cu = (ng.doc_tom_tat() or {}).get('tu_dem')
    except ValueError:
        tu_dem_cu = None
    wb = _mo_bao_cao(io.BytesIO(ng.doc_bao_cao()))
    _sheet_tong(wb)
    kq = dien_bao_cao(wb, ngay, sl['tdp'], tu_dem_cu, sl['phan_khai'])
    kq['bo_qua'], kq['canh_bao'], kq['phan_khai'] = sl['bo_qua'], sl['canh_bao'] + kq['canh_bao'], sl['phan_khai']
    dung_sheet_dia_ban(wb, ng.danh_sach_thon(), ng.hamlet_sheets(), ng.thon_cu(), ng.quy_doi_to())
    dung_sheet_luu_y(wb, ngay, sl['phan_khai'], sl['bo_qua'])
    nd = ng.luu(wb)
    kiem = None
    if tinh_lai:
        try:
            kiem = kiem_tinh_lai(nd, kq)
        except RuntimeError as e:
            kiem = {'engine': None, 'loi': [str(e)], 'tong': {}}
    kq['tinh_lai'] = kiem
    ng.ghi_tom_tat({'phien_ban': PHIEN_BAN, 'luc': datetime.now(timezone(timedelta(hours=7))).replace(tzinfo=None).isoformat(timespec='seconds'), 'may': ten_may(), 'email': email, **kq})
    for ten, r in kq['tdp'].items():
        t = {k: sum(o[k] for o in r['loai'].values()) for k in COT_MAY}
        bg = ''
        if all('giao_gcn' in o for o in r['loai'].values()):
            bg = (f', đã bàn giao VPĐK (sổ bàn giao) GCN {sum(o["giao_gcn"] for o in r["loai"].values())}, '
                  f'đơn {sum(o["giao_don"] for o in r["loai"].values())}')
        ng_ds = r['loai'][MA_NGOAI]
        if ng_ds['thu_gcn'] or ng_ds['thu_don']:
            bg += f', trong đó chưa khớp danh sách phân khai GCN {ng_ds["thu_gcn"]}, đơn {ng_ds["thu_don"]}'
        in_ra(f'{OK} {ten}: {t["tong"]} thửa — ' + ', '.join(f'{TEN_COT[k]} {t[k]}' for k in COT_MAY if k != 'tong') + bg
              + (f' ({r["doi"]} dòng đổi)' if r['doi'] else ' (không đổi)'))
    if kq['bo_qua']:
        in_ra(f'   Chưa có thửa Bước 1 lẫn hồ sơ, giữ nguyên: {", ".join(kq["bo_qua"])}')
    for c in kq['canh_bao']:
        in_ra(f'{WARN} {c}')
    in_ra(f'{OK} Đã ghi {ng.description()} (ngày {ngay:%d/%m/%Y})')
    ma = 0
    if kiem is not None:
        if kiem['engine'] is None:
            in_ra(f'{WARN} Không tính thử công thức: ' + (kiem['loi'][0] if kiem['loi'] else 'máy không có LibreOffice (Excel tự tính khi mở)'))
        elif kiem['loi']:
            ma = 1
            in_ra(f'{ERR} Công thức lỗi sau khi điền: {"; ".join(kiem["loi"][:5])}')
        else:
            in_ra(f'{OK} Công thức tính được (LibreOffice). {SHEET_TONG}:')
            for tdp, s in kiem['tong'].items():
                if tdp in kq['tdp']:
                    in_ra(f'   {tdp}: tổng phân khai {s["tong"]}, thu thập GCN {s["thu_gcn"]}, hoàn thiện Biểu 01 {s["hoan_gcn"]}, '
                          f'thu thập đơn {s["thu_don"]}, hoàn thiện đơn {s["hoan_don"]}, còn phải làm {s["con"]}')
    return ma, kq


# ---------------------------------------------------------------- lịch (Task Scheduler) và dòng lệnh
def lenh_lich(gio):
    py = Path(sys.executable)
    exe = py.with_name('pythonw.exe') if py.with_name('pythonw.exe').exists() else py   # pythonw: không bật cửa sổ đen
    tr = f'"{exe}" -X utf8 "{Path(__file__).resolve()}" --lich'
    if len(tr) > 261:
        raise ValueError(f'Lệnh lịch dài {len(tr)} ký tự, Task Scheduler chỉ nhận 261 — chuyển dự án vào thư mục có đường dẫn ngắn hơn')
    return ['schtasks', '/Create', '/F', '/SC', 'HOURLY', '/MO', str(gio), '/TN', TEN_LICH, '/TR', tr]


def _schtasks(lenh, chay_lenh):
    r = chay_lenh(lenh, capture_output=True, text=True, errors='replace')
    return r.returncode, (r.stdout or '') + (r.stderr or '')


def _chay_may(dia_ban, a):
    try:
        ma, _ = chay(NguonMay(dia_ban), tinh_lai=not a.khong_tinh_lai, email=os.environ.get('GTDD_NGUOI', ''))
        return ma
    except PermissionError:
        print(f'{ERR} {dia_ban}: không ghi được file báo cáo — đang mở trong Excel? Đóng rồi chạy lại')
        return 1
    except OSError as e:
        print(f'{ERR} {dia_ban}: không ghi được file báo cáo ({e}) — chạy lại')
        return 1
    except ValueError as e:
        print(f'{ERR} {dia_ban}: {e}')
        return 1
    except Exception as e:  # noqa: BLE001 — lịch 2 giờ/lần: một địa bàn lỗi (sổ hỏng, tien_do thiếu khóa) không dừng các địa bàn sau (11/11/2026)
        print(f'{ERR} {dia_ban}: lỗi chương trình ({type(e).__name__}: {e}) — báo người bảo trì; địa bàn khác vẫn cập nhật')
        return 1


def _lich(a):
    """Một lượt mọi địa bàn trên máy (lịch 2 giờ/lần): địa bàn chưa có file báo cáo thì bỏ qua (không tự tạo)."""
    ma = 0
    for db in config.liet_ke_dia_ban(config.DATA_ROOT):
        if not NguonMay(db).co_bao_cao():
            print(f'{WARN} {db}: chưa có file báo cáo ngày — bỏ qua')
            continue
        ma = _chay_may(db, a) or ma
    return ma


def main(argv=None, chay_lenh=subprocess.run):
    p = argparse.ArgumentParser(description='Báo cáo công việc hằng ngày cho xã / phường: tạo file theo mẫu (sheet TỔNG HỢP + mỗi thôn '
                                            'một sheet sáu dòng loại đất) và ghi số liệu lũy kế hôm nay của từng thôn; Tổng phân khai '
                                            'tự tính từ danh sách phân loại Bước 1 chia theo thôn dựa trên tờ bản đồ (như Bước 1 Tách '
                                            'theo thôn); cuối file có sheet tờ bản đồ thôn cũ, sheet quy đổi tờ bản đồ và sheet lưu ý (thửa ở tờ '
                                            'chưa gán thôn…)')
    config.them_tham_so_dia_ban(p)
    p.add_argument('--khong-tinh-lai', action='store_true', help='không tính thử công thức bằng LibreOffice sau khi ghi')
    g = p.add_mutually_exclusive_group()
    g.add_argument('--lich', action='store_true', help='một lượt mọi địa bàn đã có file, ghi log data/_he_thong/bao_cao_ngay/<ngày>.log (lịch gọi)')
    g.add_argument('--cai-lich', action='store_true', help='đăng ký Task Scheduler chạy --lich định kỳ (máy quản trị)')
    g.add_argument('--go-lich', action='store_true', help='gỡ lịch đã đăng ký')
    p.add_argument('--gio', type=int, default=2, help='với --cai-lich: mấy giờ một lượt (mặc định 2)')
    a = p.parse_args(argv)
    if a.cai_lich or a.go_lich:
        try:
            lenh = lenh_lich(a.gio) if a.cai_lich else ['schtasks', '/Delete', '/F', '/TN', TEN_LICH]
        except ValueError as e:
            print(f'{ERR} {e}')
            return 1
        ma, ra = _schtasks(lenh, chay_lenh)
        if ma:
            print(f'{ERR} schtasks lỗi (mã {ma}): {ra.strip()}')
            return 1
        print(f'{OK} ' + (f'Đã đặt lịch "{TEN_LICH}" mỗi {a.gio} giờ (Task Scheduler, tài khoản Windows đang đăng nhập)'
                          if a.cai_lich else f'Đã gỡ lịch "{TEN_LICH}"'))
        return 0
    if a.lich:
        thu_muc = Path(config.HE_THONG_DIR) / 'bao_cao_ngay'
        thu_muc.mkdir(parents=True, exist_ok=True)
        with open(thu_muc / f'{datetime.now():%Y-%m-%d}.log', 'a', encoding='utf-8') as f, \
                contextlib.redirect_stdout(f), contextlib.redirect_stderr(f):
            print(f'--- {datetime.now():%Y-%m-%d %H:%M:%S}')
            return _lich(a)
    config.ap_dung_dia_ban(a)
    return _chay_may(config.DIA_BAN, a)


if __name__ == '__main__':
    sys.exit(main())
