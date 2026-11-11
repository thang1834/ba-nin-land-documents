"""
Báo cáo ngày cho xã / phường: file Excel "BÁO CÁO HẰNG NGÀY" dựng từ mẫu trong code (tao_mau — theo mẫu người dùng gửi 09/11/2026:
sheet BÁO CÁO TỔNG lấy số từ sheet con bằng công thức, mỗi thôn / TDP trong thon.json một sheet, mỗi ngày một dòng), tự tạo khi địa
bàn chưa có (tab Báo cáo ngày của trang Tiến độ hoặc lượt chạy đầu — không còn tải mẫu lên), rồi mỗi lượt điền số liệu HÔM NAY của từng thôn.

Sheet thôn: cột A ngày; B/C/D/E = số PHÁT SINH trong ngày: đơn ĐKĐĐ / hồ sơ đã thu thập / cần quy chủ / đã quy chủ; F không sử dụng
(nhập tay); G–K lũy kế bằng SUMIF; L còn cần quy chủ. Ô C4 TỔNG SỐ HỒ SƠ điền lúc tạo file (số thửa Bước 1 của thôn), sửa tay được.
Số liệu một thôn (09/11/2026, cùng cách tính với trang Tiến độ — thửa thuộc thôn theo tờ bản đồ trong thon.json "to_ban_do", phiên
Bước 1 chạy riêng cho thôn thì thửa của phiên đó cũng thuộc thôn):
  ĐƠN ĐKĐĐ           thửa trong sổ theo dõi đã nộp đơn ĐKĐĐ (cột Đơn ĐKĐĐ / Đã thu CCCD).
  ĐÃ THU THẬP        thửa trong sổ theo dõi đã có hồ sơ GCN/GT (cột Hồ sơ GCN/GT / Đã thu GCN).
  CẦN QUY CHỦ        thửa Bước 1 thuộc nhóm chưa có chủ (Đất ở / NN chưa có chủ, UBND, Đất khác) — như trang Tiến độ.
  ĐÃ QUY CHỦ         thửa cần quy chủ đã có tên chủ (cột Tên chủ của file phân loại, nhật ký quy chủ trên bản đồ phủ lên).
Số ghi vào dòng hôm nay = lũy kế hôm nay − tổng các dòng ngày trước (chạy lại trong ngày ghi đè dòng hôm nay; âm vẫn ghi để lũy kế
đúng, có cảnh báo). Thôn chưa có thửa Bước 1 lẫn dòng sổ thì sheet giữ nguyên. Chỉ chế độ máy (như trang Tiến độ).

  python -X utf8 scripts/bao_cao_ngay.py                                        # địa bàn đang chọn: tạo file nếu chưa có, ghi dòng hôm nay
  python -X utf8 scripts/bao_cao_ngay.py --cai-lich [--gio 2]                   # máy quản trị: Task Scheduler 2 giờ/lần; --go-lich gỡ
  python -X utf8 scripts/bao_cao_ngay.py --lich                                 # một lượt mọi địa bàn đã có file, log data/_he_thong/bao_cao_ngay/<ngày>.log
File làm việc: data/<địa bàn>/bao_cao_ngay/BAO_CAO_HANG_NGAY.xlsx (+ bao_cao_ngay.json tóm tắt lần chạy cho tab Báo cáo ngày của trang Tiến độ).
Xong, nếu máy có LibreOffice thì tính thử công thức trên bản sao để bắt lỗi #REF! và in bảng BÁO CÁO TỔNG (--khong-tinh-lai bỏ).
"""

import argparse
import contextlib
import copy
import io
import json
import os
import subprocess
import sys
import tempfile
import zipfile
from collections import Counter
from datetime import date, datetime
from pathlib import Path

import openpyxl
from openpyxl.formula.translate import Translator
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402
import excel_io  # noqa: E402
from kho import ten_may  # noqa: E402

OK, WARN, ERR = '✓', '⚠', '✗'
SHEET_TONG = 'BÁO CÁO TỔNG'
DONG_DAU, DONG_CUOI = 7, 1196               # dòng ngày đầu / cuối trong sheet thôn (công thức SUMIF tới dòng 1196)
COT_SO = {'don': 2, 'thu_thap': 3, 'can_quy_chu': 4, 'da_quy_chu': 5}       # B–E: số phát sinh trong ngày
COT_KHONG_SU_DUNG = 6                       # F: nhập tay
COT_CONG_THUC = range(7, 13)                # G–L: lũy kế (SUMIF) và còn cần quy chủ — chép từ dòng trên khi thêm dòng ngày
SO_COT = 12
O_TONG = {'E4': '=SUM(C7:C1196)', 'G4': '=SUM(D7:D1196)', 'I4': '=SUM(B7:B1196)', 'E5': '=SUM(E7:E1196)', 'G5': '=SUM(F7:F1196)',
          'C5': '=IF(C4="","",MAX(0,C4-E5))'}                                  # ghi khi ô trống
TEN_COT = {'don': 'đơn ĐKĐĐ', 'thu_thap': 'đã thu thập', 'can_quy_chu': 'cần quy chủ', 'da_quy_chu': 'đã quy chủ'}
TEN_TOM_TAT = 'bao_cao_ngay.json'
TEN_LICH = 'GTDD bao cao ngay'

# ---- mẫu (màu, chữ theo file người dùng gửi 09/11/2026)
FONT = 'Times New Roman'
MAU_TIEU_DE, MAU_DAU_BANG, MAU_DAU_THON = '16335B', '0C6D77', '0A6B7A'
MAU_KPI, MAU_O_CHU, MAU_NHAP, MAU_XAM, MAU_LUY_KE = 'FFF2CC', '00FFFF', 'FFFF00', 'CCCCCC', 'E8F2F9'
DAU_BANG_TONG = ['STT', 'THÔN / TDP', 'TỔNG HỒ SƠ', 'ĐÃ THU THẬP', 'ĐƠN ĐKĐĐ', 'CẦN QUY CHỦ', 'ĐÃ QUY CHỦ', 'KHÔNG SỬ DỤNG',
                 'CÒN CẦN QUY CHỦ', 'TỶ LỆ THU THẬP', 'TỶ LỆ QUY CHỦ']
DAU_BANG_THON = ['NGÀY', 'ĐƠN ĐĂNG KÝ ĐẤT ĐAI', 'SỐ HỒ SƠ ĐÃ THU THẬP', 'SỐ HỒ SƠ CẦN QUY CHỦ', 'SỐ HỒ SƠ ĐÃ QUY CHỦ', 'KHÔNG SỬ DỤNG',
                 'LŨY KẾ ĐƠN ĐKĐĐ', 'LŨY KẾ ĐÃ THU THẬP', 'LŨY KẾ CẦN QUY CHỦ', 'LŨY KẾ ĐÃ QUY CHỦ', 'LŨY KẾ KHÔNG SỬ DỤNG', 'CÒN CẦN QUY CHỦ']
# ô tham chiếu của BÁO CÁO TỔNG tới sheet thôn, theo thứ tự cột C–H của bảng tổng
O_THON_TRONG_TONG = ['C4', 'E4', 'I4', 'G4', 'E5', 'G5']


def _tien_do():
    """ui/core/tien_do.py (thuần Python, không streamlit): đếm thửa Bước 1 / sổ theo dõi — cùng quy tắc với trang Tiến độ."""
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
    """{khóa thôn: tên sheet} của file, bỏ sheet BÁO CÁO TỔNG; hai sheet cùng khóa → giữ sheet đầu. → (khớp, cảnh báo)."""
    khop, canh_bao = {}, []
    for ten in ten_sheet:
        if config.chuan_tdp(ten) == config.chuan_tdp(SHEET_TONG):      # tên sheet tổng gõ dấu tổ hợp / hoa thường khác vẫn nhận ra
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


def _o(ws, o, gia_tri=None, *, dam=False, mau_chu=None, nen=None, dinh_dang=None, canh='center', doc='center', xuong_dong=False, vien=False):
    c = ws[o] if isinstance(o, str) else ws.cell(*o)
    if gia_tri is not None:
        c.value = gia_tri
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


def tao_mau(ten_dia_ban, thon, muc_tieu=None, tong_thon=None):
    """Workbook BÁO CÁO HẰNG NGÀY trắng: sheet BÁO CÁO TỔNG + mỗi thôn trong `thon` một sheet (theo thứ tự). muc_tieu → ô B3 (tổng thửa
    toàn địa bàn), tong_thon {thôn: số} → ô C4 TỔNG SỐ HỒ SƠ của sheet thôn (trống nếu không có). Thôn trống → ValueError."""
    thon = [t for t in thon if str(t).strip()]
    if not thon:
        raise ValueError('không có thôn / TDP nào để tạo sheet — khai thon.json (trang Địa bàn làm việc → Sửa danh sách thôn)')
    ten_dia_ban = str(ten_dia_ban or '').strip()
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = SHEET_TONG
    n = len(thon)
    dong_cuoi, dong_tong = 6 + n, 7 + n
    for r, chu in ((1, f'BÁO CÁO HẰNG NGÀY - {ten_dia_ban.upper()}'.rstrip(' -')),
                   (2, f'TỔNG HỢP {n} THÔN / TDP • BÁO CÁO LŨY KẾ THEO NGÀY')):
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=len(DAU_BANG_TONG))
        _o(ws, (r, 1), chu, dam=True, mau_chu='FFFFFF', nen=MAU_TIEU_DE)
        ws.row_dimensions[r].height = 24
    kpi = [('A3', 'MỤC TIÊU (TỔNG SỐ THỬA)', 'B3', muc_tieu, '#,##0'), ('C3', 'NGÀY BÁO CÁO', 'D3', '=TODAY()', 'dd/MM/yyyy'),
           ('A4', 'ĐÃ THU THẬP', 'B4', f'=SUM(D7:D{dong_cuoi})', '#,##0'), ('C4', 'ĐÃ QUY CHỦ', 'D4', f'=SUM(G7:G{dong_cuoi})', '#,##0'),
           ('E4', 'CÒN CẦN QUY CHỦ', 'F4', f'=SUM(I7:I{dong_cuoi})', '#,##0'), ('G4', 'ĐƠN ĐKĐĐ', 'H4', f'=SUM(E7:E{dong_cuoi})', '#,##0'),
           ('A5', 'TỶ LỆ THU THẬP', 'B5', '=IFERROR(B4/B3,0)', '0.0%'), ('C5', 'CẦN QUY CHỦ', 'D5', f'=SUM(F7:F{dong_cuoi})', '#,##0'),
           ('E5', 'TỶ LỆ QUY CHỦ', 'F5', '=IFERROR(D4/D5,0)', '0.0%')]
    for r in (3, 4, 5):
        for c in range(1, len(DAU_BANG_TONG) + 1):
            _o(ws, (r, c), nen=MAU_KPI)
    for o_nhan, nhan, o_gia, gia, dd in kpi:
        _o(ws, o_nhan, nhan, dam=True, nen=MAU_KPI, canh='left')
        _o(ws, o_gia, gia, dam=True, nen=MAU_KPI, dinh_dang=dd)
    for c, h in enumerate(DAU_BANG_TONG, 1):
        _o(ws, (6, c), h, dam=True, mau_chu='FFFFFF', nen=MAU_DAU_BANG, xuong_dong=True)
    ws.row_dimensions[6].height = 32
    for i, t in enumerate(thon):
        r, ten = 7 + i, ten_sheet(t)
        _o(ws, (r, 1), i + 1, dam=True, vien=True)
        _o(ws, (r, 2), t, dam=True, canh='left', vien=True)
        for c, o in enumerate(O_THON_TRONG_TONG, 3):
            _o(ws, (r, c), _tham_chieu(ten, o), dinh_dang='#,##0', vien=True)
        _o(ws, (r, 9), f'=MAX(0,F{r}-G{r})', dinh_dang='#,##0', vien=True)
        _o(ws, (r, 10), f'=IFERROR(D{r}/C{r},0)', dinh_dang='0.0%', vien=True)
        _o(ws, (r, 11), f'=IFERROR(G{r}/F{r},0)', dinh_dang='0.0%', vien=True)
    _o(ws, (dong_tong, 1), nen=MAU_NHAP)
    _o(ws, (dong_tong, 2), 'TỔNG CỘNG', dam=True, nen=MAU_NHAP, canh='left')
    for c in range(3, 9):
        cot = get_column_letter(c)
        _o(ws, (dong_tong, c), f'=SUM({cot}7:{cot}{dong_cuoi})', dam=True, nen=MAU_NHAP, dinh_dang='#,##0')
    _o(ws, (dong_tong, 9), f'=MAX(0,F{dong_tong}-G{dong_tong})', dam=True, nen=MAU_NHAP, dinh_dang='#,##0')
    _o(ws, (dong_tong, 10), f'=IFERROR(D{dong_tong}/C{dong_tong},0)', dam=True, nen=MAU_NHAP, dinh_dang='0.0%')
    _o(ws, (dong_tong, 11), f'=IFERROR(G{dong_tong}/F{dong_tong},0)', dam=True, nen=MAU_NHAP, dinh_dang='0.0%')
    for c, w in zip('ABCDEFGHIJK', (24, 22, 14, 14, 13, 14, 13, 14, 16, 14, 14)):
        ws.column_dimensions[c].width = w
    ws.freeze_panes = 'A7'
    for t in thon:
        _sheet_thon(wb.create_sheet(ten_sheet(t)), t, ten_dia_ban, (tong_thon or {}).get(t))
    return wb


def _sheet_thon(ws, thon, ten_dia_ban, tong):
    ws.merge_cells('A1:L1')
    ws.merge_cells('A2:L2')
    _o(ws, 'A1', f'BÁO CÁO HẰNG NGÀY - {thon.upper()}', dam=True, mau_chu='FFFFFF', nen=MAU_TIEU_DE)
    _o(ws, 'A2', ten_dia_ban.upper(), dam=True, mau_chu='FFFFFF', nen=MAU_TIEU_DE)
    ws.row_dimensions[1].height = ws.row_dimensions[2].height = 24
    for r in (3, 4, 5):
        ws.row_dimensions[r].height = 30
        for c in range(1, SO_COT + 1):
            _o(ws, (r, c), nen=MAU_O_CHU, vien=True)
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=2)
    nhan = [('A3', 'NGÀY XEM BÁO CÁO'), ('A4', 'TỔNG SỐ HỒ SƠ'), ('D4', 'SỐ HỒ SƠ ĐÃ THU THẬP'), ('F4', 'SỐ HỒ SƠ CẦN QUY CHỦ'),
            ('H4', 'ĐƠN ĐĂNG KÝ ĐẤT ĐAI'), ('A5', 'SỐ HỒ SƠ CÒN LẠI'), ('D5', 'SỐ HỒ SƠ ĐÃ QUY CHỦ'), ('F5', 'KHÔNG SỬ DỤNG')]
    for o, chu in nhan:
        _o(ws, o, chu, dam=True, mau_chu='213347', nen=MAU_O_CHU, xuong_dong=True, vien=True)
    _o(ws, 'C3', _tham_chieu(SHEET_TONG, '$D$3'), dam=True, mau_chu='213347', nen=MAU_O_CHU, dinh_dang='dd/MM/yyyy', vien=True)
    _o(ws, 'C4', tong, dam=True, mau_chu=MAU_TIEU_DE, nen=MAU_NHAP, dinh_dang='#,##0', vien=True)     # nhập tay (điền sẵn số thửa Bước 1)
    for o, ct in O_TONG.items():
        _o(ws, o, ct, dam=True, mau_chu=MAU_TIEU_DE, nen=MAU_O_CHU, dinh_dang='#,##0', vien=True)
    for c, h in enumerate(DAU_BANG_THON, 1):
        _o(ws, (6, c), h, dam=True, mau_chu='FFFFFF', nen=MAU_DAU_THON, xuong_dong=True)
    ws.row_dimensions[6].height = 44
    cot_nguon = {7: 'B', 8: 'C', 9: 'D', 10: 'E', 11: 'F'}
    for r in range(DONG_DAU, DONG_CUOI + 1):
        _o(ws, (r, 1), nen=MAU_XAM, dinh_dang='dd/MM/yyyy', vien=True)
        for c in COT_SO.values():
            _o(ws, (r, c), nen=MAU_NHAP, dinh_dang='#,##0', vien=True)
        _o(ws, (r, COT_KHONG_SU_DUNG), nen=MAU_XAM, dinh_dang='#,##0', vien=True)
        for c, nguon in cot_nguon.items():
            _o(ws, (r, c), f'=IF(A{r}="","",SUMIF($A${DONG_DAU}:$A${DONG_CUOI},"<="&A{r},${nguon}${DONG_DAU}:${nguon}${DONG_CUOI}))',
               mau_chu='213347', nen=MAU_XAM, dinh_dang='#,##0', vien=True)
        _o(ws, (r, 12), f'=IF(A{r}="","",MAX(0,I{r}-J{r}))', mau_chu='213347', nen=MAU_LUY_KE, dinh_dang='#,##0', canh='right')
    for c, w in zip('ABCDEFGHIJKL', (14, 16, 18, 18, 18, 14, 14, 16, 16, 16, 16, 16)):
        ws.column_dimensions[c].width = w
    ws.freeze_panes = 'A7'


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
    try:
        return float(v) if v not in (None, '') else 0.0
    except (TypeError, ValueError):
        return 0.0


def doc_dong_ngay(ws):
    """[(dòng, ngày, [B, C, D, E])] các dòng có ngày ở cột A (dòng 7 trở đi)."""
    out = []
    for r in range(DONG_DAU, min(ws.max_row, DONG_CUOI) + 1):
        ng = _ngay(ws.cell(r, 1).value)
        if ng:
            out.append((r, ng, [ws.cell(r, c).value for c in COT_SO.values()]))
    return out


def them_dong_ngay(ws, dong_truoc, dong_moi, ngay):
    """Dòng ngày mới ngay sau dòng ngày cuối: A = ngày, định dạng chép từ dòng trên, G–L chép công thức dời dòng (Translator) —
    cũng ghi đè công thức sẵn có ở dòng đó của mẫu. → cảnh báo."""
    canh_bao = []
    for c in range(1, SO_COT + 1):
        goc, o = ws.cell(dong_truoc, c), ws.cell(dong_moi, c)
        o.font, o.border, o.alignment = copy.copy(goc.font), copy.copy(goc.border), copy.copy(goc.alignment)
        o.fill, o.number_format = copy.copy(goc.fill), goc.number_format
        if c in COT_CONG_THUC:
            ct = goc.value
            if isinstance(ct, str) and ct.startswith('='):
                cot = get_column_letter(c)
                o.value = Translator(ct, origin=f'{cot}{dong_truoc}').translate_formula(f'{cot}{dong_moi}')
            else:
                canh_bao.append(f'cột {get_column_letter(c)} dòng {dong_truoc} không có công thức để chép xuống dòng {dong_moi}')
    ws.cell(dong_moi, 1).value = datetime(ngay.year, ngay.month, ngay.day)
    return canh_bao


def dien_sheet_tdp(ws, ngay, so_lieu):
    """Ghi dòng ngay của sheet thôn: B–E = lũy kế hôm nay (so_lieu) − tổng các dòng ngày trước; chạy lại cùng ngày ghi đè.
    → {'dong', 'tang', 'luy_ke', 'them_dong', 'canh_bao'}; ValueError khi file không điền được."""
    canh_bao = []
    for o, ct in O_TONG.items():
        if ws[o].value in (None, ''):
            ws[o].value = ct
            canh_bao.append(f'ô {o} trống — đã ghi công thức {ct}')
    dong = doc_dong_ngay(ws)
    truoc = {k: 0.0 for k in COT_SO}
    dong_nay, sau = None, 0
    for r, ng, gt in dong:
        if ng < ngay:
            for k, v in zip(COT_SO, gt):
                truoc[k] += _so(v)
        elif ng == ngay:
            dong_nay = dong_nay or r
        elif any(v not in (None, '') for v in gt):
            sau += 1
    them = False
    if dong_nay is None:
        if dong and ngay < dong[-1][1]:
            raise ValueError(f'sheet "{ws.title}" không có dòng ngày {ngay:%d/%m/%Y} dù có dòng ngày sau đó — thêm dòng đúng ngày vào file')
        dong_moi = dong[-1][0] + 1 if dong else DONG_DAU
        if dong_moi > DONG_CUOI:
            raise ValueError(f'sheet "{ws.title}" đã hết chỗ (dòng {DONG_CUOI}) — mở rộng file')
        if dong:
            canh_bao += them_dong_ngay(ws, dong[-1][0], dong_moi, ngay)
        else:
            ws.cell(dong_moi, 1).value = datetime(ngay.year, ngay.month, ngay.day)
        dong_nay, them = dong_moi, True
    tang = {}
    for k, c in COT_SO.items():
        tang[k] = int(round(so_lieu[k] - truoc[k]))
        ws.cell(dong_nay, c).value = tang[k]
        if tang[k] < 0:
            canh_bao.append(f'{TEN_COT[k]} hôm nay {so_lieu[k]} nhỏ hơn lũy kế các ngày trước {int(truoc[k])} — ghi số âm để lũy kế đúng')
    if sau:
        canh_bao.append(f'có số liệu ở {sau} dòng sau ngày {ngay:%d/%m/%Y} — lũy kế các ngày đó sẽ cộng cả hôm nay')
    return {'dong': dong_nay, 'tang': tang, 'luy_ke': {k: int(so_lieu[k]) for k in COT_SO}, 'them_dong': them, 'canh_bao': canh_bao}


def dien_bao_cao(wb, ngay, so_lieu):
    """Điền dòng ngay cho các sheet trong so_lieu (kết quả so_lieu_hien_tai()['tdp']); sheet BÁO CÁO TỔNG, cột F, ô C4 không đụng.
    → {'ngay', 'tdp': {tên sheet: kết quả dien_sheet_tdp + 'tdp'}, 'canh_bao'}."""
    kq = {'ngay': ngay.isoformat(), 'tdp': {}, 'canh_bao': []}
    for ten, s in so_lieu.items():
        r = dien_sheet_tdp(wb[ten], ngay, s)
        kq['canh_bao'] += [f'{ten}: {c}' for c in r.pop('canh_bao')]
        kq['tdp'][ten] = {**r, 'tdp': s['tdp']}
    wb.calculation.fullCalcOnLoad = True        # openpyxl không tính công thức: Excel tính lại khi mở
    return kq


def _mo_bao_cao(nguon, **kw):
    """openpyxl.load_workbook file báo cáo ngày. File 0 byte / hỏng → ValueError câu tiếng Việt (openpyxl ném zipfile.BadZipFile — không
    phải OSError / ValueError, lọt qua mọi chỗ bắt lỗi của trang và lượt lịch, làm vỡ trang Báo cáo ngày; 10/11/2026)."""
    try:
        return openpyxl.load_workbook(nguon, **kw)
    except zipfile.BadZipFile as e:
        raise ValueError(f'file báo cáo {config.BAO_CAO_NGAY_FILE} hỏng hoặc rỗng (không phải file Excel đọc được) — đóng Excel nếu '
                         'đang mở, hoặc đổi tên / xóa file để chương trình tạo lại theo mẫu') from e


def doc_tong_hop(nd):
    """Nội dung file báo cáo cho trang (openpyxl không tính công thức nên cộng lại ở đây): {'muc_tieu' (B3), 'thon': [{'thon', 'tong' (C4),
    'don', 'thu_thap', 'can_quy_chu', 'da_quy_chu', 'khong_su_dung' (tổng các dòng ngày), 'ngay': [(ngày, đơn, thu thập, cần, đã, ksd)]
    theo ngày tăng dần}]}. nd: bytes của file."""
    wb = _mo_bao_cao(io.BytesIO(nd), read_only=True)
    try:
        out = {'muc_tieu': None, 'thon': []}
        for ws in wb.worksheets:
            if config.chuan_tdp(ws.title) == config.chuan_tdp(SHEET_TONG):
                b3 = ws['B3'].value
                out['muc_tieu'] = int(b3) if isinstance(b3, (int, float)) else None
                continue
            c4 = ws['C4'].value
            r = {'thon': ws.title, 'tong': int(c4) if isinstance(c4, (int, float)) else None, 'ngay': []}
            for row in ws.iter_rows(min_row=DONG_DAU, max_row=DONG_CUOI, max_col=COT_KHONG_SU_DUNG, values_only=True):
                ng = _ngay(row[0]) if row else None
                if ng:
                    r['ngay'].append((ng, *[int(round(_so(v))) for v in (list(row[1:]) + [None] * 5)[:5]]))
            r['ngay'].sort(key=lambda x: x[0])
            for i, k in enumerate(list(COT_SO) + ['khong_su_dung'], 1):
                r[k] = sum(x[i] for x in r['ngay'])
            out['thon'].append(r)
        return out
    finally:
        wb.close()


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

    def doc_nhat_ky(self):
        """Quy chủ trên bản đồ (05/11/2026): giá trị mới nhất theo thửa trong ban_do/nhat_ky_quy_chu.xlsx; file hỏng → ValueError."""
        import quy_chu
        return quy_chu.moi_nhat(quy_chu.doc_nhat_ky(self.d['BAN_DO_NHAT_KY']))

    def so_path(self):
        return self.d['THEO_DOI_PATH']

    def co_bao_cao(self):
        return self.tep.exists()

    def doc_bao_cao(self):
        return self.tep.read_bytes()

    def tao_bao_cao(self, thon):
        """Dựng file báo cáo theo mẫu (tao_mau) cho `thon`, C4 / B3 điền số thửa Bước 1 nếu tính được. → danh sách thôn."""
        try:
            sl, _ = so_lieu_thon(self, thon)
        except ValueError:                      # nhật ký quy chủ hỏng…: vẫn tạo file, ô tổng để trống
            sl = {}
        tong = {t: sl[config.chuan_tdp(t)]['thua'] for t in thon if sl.get(config.chuan_tdp(t), {}).get('thua')}
        wb = tao_mau(self.ten(), thon, sum(tong.values()) or None, tong)
        self.tep.parent.mkdir(parents=True, exist_ok=True)
        buf = io.BytesIO()
        wb.save(buf)
        self._ghi(self.tep, buf.getvalue())
        return thon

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

    def ghi_bao_cao(self, nd, tom_tat):
        self._ghi(self.tep, nd)
        self._ghi(self.tep.parent / TEN_TOM_TAT, json.dumps(tom_tat, ensure_ascii=False, indent=1).encode('utf-8'))

    def doc_tom_tat(self):
        """Tóm tắt lần cập nhật gần nhất; None khi chưa có file. File có mà không đọc được (cụt, hỏng) → ValueError để trang báo đúng
        nguyên nhân, không coi là "chưa cập nhật lần nào" (rà soát T2-207)."""
        f = self.tep.parent / TEN_TOM_TAT
        if not f.exists():
            return None
        try:
            return json.loads(f.read_text(encoding='utf-8'))
        except (OSError, ValueError) as e:
            raise ValueError(f'không đọc được {TEN_TOM_TAT} ({type(e).__name__}: {e})') from e


# ---------------------------------------------------------------- tính và điền
def _to_cua(ma):
    return config.chuan_to(ma.split('_', 1)[0]) if '_' in ma else config.chuan_to(ma)


def so_lieu_thon(ng, thon):
    """Số liệu hôm nay của từng thôn trong `thon` → ({khóa chuan_tdp: {'tdp', 'thua' (số thửa Bước 1), 'can_quy_chu', 'da_quy_chu',
    'thu_thap', 'don'}}, cảnh báo). Thửa thuộc thôn theo tờ bản đồ (thon.json "to_ban_do"); thửa của phiên Bước 1 mang tên thôn mà
    tờ chưa gán thì về thôn đó; còn lại không tính, có cảnh báo. Nhật ký quy chủ hỏng → ValueError."""
    TD = _tien_do()
    thon_cua = {}
    for th, ds in ng.to_thon().items():
        for t in ds:
            thon_cua.setdefault(config.chuan_to(t), config.chuan_tdp(th))
    out = {config.chuan_tdp(t): {'tdp': t, 'thua': 0, 'can_quy_chu': 0, 'da_quy_chu': 0, 'thu_thap': 0, 'don': 0} for t in thon}
    nhat_ky = ng.doc_nhat_ky()
    chua_gan, da = Counter(), set()
    for tdp, ma, _, f in ng.phien_buoc1():
        thua = {}
        if TD.dem_phan_loai(f, nhat_ky, thua) is None:
            continue
        k_phien = khoa_tdp(tdp)
        for m, b in thua.items():
            if m in da:
                continue
            da.add(m)
            k = thon_cua.get(_to_cua(m), k_phien)
            if k not in out:
                chua_gan[_to_cua(m)] += 1
                continue
            r = out[k]
            r['thua'] += 1
            r['can_quy_chu'] += bool(b['can'])
            r['da_quy_chu'] += bool(b['can'] and b['quy'])
    thua_so = {}
    TD.dem_so_theo_doi(ng.so_path(), thua_so)
    for m, s in thua_so.items():
        k = thon_cua.get(_to_cua(m))
        if k not in out:
            if s.get('gcn') or s.get('don'):
                chua_gan[_to_cua(m)] += 1
            continue
        out[k]['thu_thap'] += bool(s.get('gcn'))
        out[k]['don'] += bool(s.get('don'))
    canh_bao = []
    if chua_gan:
        to = sorted(chua_gan, key=lambda t: (not t.isdigit(), int(t) if t.isdigit() else 0, t))
        canh_bao.append(f'{sum(chua_gan.values())} thửa ở tờ chưa gán thôn ({config.chuoi_day_to(to)}) không tính cho thôn nào — gán tờ cho '
                        'thôn ở trang Địa bàn làm việc (Sửa danh sách thôn)')
    return out, canh_bao


def so_lieu_hien_tai(ng, wb=None):
    """Số liệu hôm nay của từng thôn có sheet trong file báo cáo (chưa ghi gì) → {'tdp': {tên sheet: {'tdp', 'tong' (C4), 'don',
    'thu_thap', 'can_quy_chu', 'da_quy_chu'}}, 'bo_qua': [sheet chưa có số liệu nào], 'canh_bao': [...]}. wb: workbook đã mở (khi điền)."""
    if wb is None:
        wb = _mo_bao_cao(io.BytesIO(ng.doc_bao_cao()), read_only=True)
    khop, canh_bao = khop_sheet_tdp(wb.sheetnames)
    sl, cb = so_lieu_thon(ng, [ten for ten in khop.values()])
    out = {'tdp': {}, 'bo_qua': [], 'canh_bao': canh_bao + cb}
    for k, ten in khop.items():
        s = sl.get(k)
        if not s or not (s['thua'] or s['thu_thap'] or s['don']):
            out['bo_qua'].append(ten)
            continue
        tong = wb[ten]['C4'].value
        out['tdp'][ten] = {'tdp': s['tdp'], 'tong': int(tong) if isinstance(tong, (int, float)) else None,
                           **{c: s[c] for c in COT_SO}}
    for t in ng.danh_sach_thon():
        if config.chuan_tdp(t) not in khop:
            out['canh_bao'].append(f'thôn "{t}" chưa có sheet trong file báo cáo — xóa file để tạo lại theo mẫu (dòng ngày đã ghi sẽ mất)')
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
    for ten, r in kq['tdp'].items():
        for c in COT_CONG_THUC:
            v = wb[ten].cell(r['dong'], c).value
            if _loi(v):
                loi.append(f'{ten}!{get_column_letter(c)}{r["dong"]} = {v}')
    ten_tong = next((s for s in wb.sheetnames if config.chuan_tdp(s) == config.chuan_tdp(SHEET_TONG)), None)
    if ten_tong:
        for row in wb[ten_tong].iter_rows(min_row=7, max_row=6 + len(wb.sheetnames), values_only=True):
            if row[1] in (None, '') or not isinstance(row[0], (int, float)):
                continue
            tong[config.nfc(row[1])] = {'tong': row[2], 'thu_thap': row[3], 'don': row[4], 'can_quy_chu': row[5], 'da_quy_chu': row[6],
                                        'con': row[8]}
            loi += [f'{SHEET_TONG} "{row[1]}": {v}' for v in row[2:11] if _loi(v)]
    return {'engine': 'libreoffice', 'loi': loi, 'tong': tong}


def chay(ng, ngay=None, tinh_lai=True, email=''):
    """Một lượt cho một địa bàn: tạo file theo mẫu nếu chưa có → tính số liệu → điền → ghi file (+ json) → tính thử. → (mã thoát, kết quả)."""
    ngay = ngay or date.today()
    if not ng.co_bao_cao():
        thon = ng.danh_sach_thon()
        if not thon:
            print(f'{ERR} Chưa có thôn / TDP nào trong thon.json của địa bàn — khai ở trang Địa bàn làm việc (Sửa danh sách thôn) rồi chạy lại')
            return 1, None
        ng.tao_bao_cao(thon)
        print(f'{OK} Đã tạo {ng.mo_ta()} theo mẫu: {len(thon)} thôn / TDP ({", ".join(thon)})')
    wb = _mo_bao_cao(io.BytesIO(ng.doc_bao_cao()))
    sl = so_lieu_hien_tai(ng, wb)
    if not sl['tdp']:
        print(f'{ERR} Chưa thôn nào có thửa Bước 1 hay dòng sổ theo dõi (sheet: {", ".join(sl["bo_qua"][:5])}{"…" if len(sl["bo_qua"]) > 5 else ""})')
        for c in sl['canh_bao']:
            print(f'{WARN} {c}')
        return 1, None
    kq = dien_bao_cao(wb, ngay, sl['tdp'])
    kq['bo_qua'], kq['canh_bao'] = sl['bo_qua'], sl['canh_bao'] + kq['canh_bao']
    buf = io.BytesIO()
    wb.save(buf)
    nd = buf.getvalue()
    kiem = None
    if tinh_lai:
        try:
            kiem = kiem_tinh_lai(nd, kq)
        except RuntimeError as e:
            kiem = {'engine': None, 'loi': [str(e)], 'tong': {}}
    kq['tinh_lai'] = kiem
    tom_tat = {'phien_ban': 2, 'luc': datetime.now().isoformat(timespec='seconds'), 'may': ten_may(), 'email': email, **kq}
    ng.ghi_bao_cao(nd, tom_tat)
    for ten, r in kq['tdp'].items():
        t, l = r['tang'], r['luy_ke']
        print(f'{OK} {ten} dòng {r["dong"]}{" mới" if r["them_dong"] else ""}: đơn ĐKĐĐ {t["don"]:+d}, thu thập {t["thu_thap"]:+d}, '
              f'cần quy chủ {t["can_quy_chu"]:+d}, đã quy chủ {t["da_quy_chu"]:+d} '
              f'— lũy kế {l["don"]} / {l["thu_thap"]} / {l["can_quy_chu"]} / {l["da_quy_chu"]}')
    if kq['bo_qua']:
        print(f'   Chưa có số liệu, giữ nguyên: {", ".join(kq["bo_qua"])}')
    for c in kq['canh_bao']:
        print(f'{WARN} {c}')
    print(f'{OK} Đã ghi {ng.mo_ta()} (ngày {ngay:%d/%m/%Y})')
    ma = 0
    if kiem is not None:
        if kiem['engine'] is None:
            print(f'{WARN} Không tính thử công thức: ' + (kiem['loi'][0] if kiem['loi'] else 'máy không có LibreOffice (Excel tự tính khi mở)'))
        elif kiem['loi']:
            ma = 1
            print(f'{ERR} Công thức lỗi sau khi điền: {"; ".join(kiem["loi"][:5])}')
        else:
            print(f'{OK} Công thức tính được (LibreOffice). {SHEET_TONG}:')
            for tdp, s in kiem['tong'].items():
                if tdp in kq['tdp']:
                    print(f'   {tdp}: tổng {s["tong"]}, đã thu thập {s["thu_thap"]}, đơn {s["don"]}, cần quy chủ {s["can_quy_chu"]}, '
                          f'đã quy chủ {s["da_quy_chu"]}, còn {s["con"]}')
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
    p = argparse.ArgumentParser(description='Báo cáo ngày cho xã / phường: tạo file BÁO CÁO HẰNG NGÀY theo mẫu (mỗi thôn một sheet) và '
                                            'điền số liệu hôm nay của từng thôn')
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
