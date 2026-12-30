"""Dữ liệu giả có cấu trúc cho bộ ca báo cáo ngày: địa bàn (thôn, tờ, thôn cũ, quy đổi tờ), thửa Bước 1, dòng rà soát, sổ bàn giao, và
file báo cáo dựng bằng chính create_template / use_locality_sheet rồi SỬA TAY như người dùng (gõ số, gõ đè ô xám, xóa, đổi tên sheet, thêm sheet,
gộp ô, khung cũ trước 17/11/2026). Không có dữ liệu thật: tên thôn, mã hồ sơ, số tờ đều bịa."""

import random
import unicodedata
from datetime import date, datetime, time, timedelta

from openpyxl.cell.cell import MergedCell
from openpyxl.styles import PatternFill
from openpyxl.utils import get_column_letter

from chung import B, config, luu_mo

TEN = ['An Lạc', 'Bích Động', 'Hùng Lãm 1', 'Hùng Lãm 2', 'Đông', 'Tây', 'Hoàng Lạt', 'Vũ Xá', '12', 'Trung', 'Hố Trúc', 'An Đức',
       'Triệu', 'Bưởi', 'Dục Quang', 'Nam Sơn']
TEN_CU = ['Triệu', 'Bưởi', 'Hoàng Lạt cũ', 'Đông Thượng', 'Xóm Chùa', 'Yên Lư']
NHOM = ['Đất ở', 'Đất nông nghiệp', 'Đất UBND', 'Đất khác']
TT = ['Đã kiểm', 'Đã kiểm', 'Chưa kiểm', 'Loại bỏ', '', None, ' Đã kiểm ', 'đã kiểm']
LOAI = ['ONT', 'LUC', 'ODT', 'CLN', '', 'BHK', None]


def bien_the(rd, t):
    """Tên thôn như người gõ: tiền tố TDP / Thôn, NFD, hoa, khoảng trắng thừa, ký tự cấm trong tên sheet, rất dài…"""
    x = rd.random()
    if x < .10:
        return 'TDP ' + t
    if x < .15:
        return 'Thôn ' + t
    if x < .19:
        return unicodedata.normalize('NFD', t)
    if x < .22:
        return t.upper()
    if x < .25:
        return '  ' + t.replace(' ', '   ') + ' '
    if x < .27:
        return t + ' [cũ]/x*'
    if x < .29:
        return (t + ' ') * 5
    if x < .30:
        return rd.choice(['Tổng hợp', 'LƯU Ý', 'tờ bản đồ thôn cũ', '***', 'Sheet', 'Tổ dân phố ' + t, t + '_2', t + ' (1)'])
    return t


def ds_thon(rd, n=None):
    n = n or rd.choice([1, 1, 2, 2, 3, 3, 4])
    out = []
    for t in rd.sample(TEN, n):
        out.append(bien_the(rd, t))
    if rd.random() < .08:
        out.append(bien_the(rd, rd.choice(out).strip() or 'An'))       # trùng thôn theo khóa
    return out


def dia_ban(rd, thon):
    """(sheet_village, old_village, quy_doi) cho danh sách thôn: tờ 1–30, có tờ chung hai thôn, thôn chưa khai tờ; thôn cũ (có thôn cũ tách
    khai ở hai thôn); bảng quy đổi kiểu mac_dinh / xa_cu / không có."""
    to_thon, thon_cu = {}, {}
    to = list(range(1, 31))
    for t in thon:
        if rd.random() < .15:
            continue
        ds = rd.sample(to, rd.randint(1, 6))
        to_thon[t] = [str(x) for x in ds]
    if len(to_thon) >= 2 and rd.random() < .5:                         # tờ chung
        a, b = rd.sample(list(to_thon), 2)
        to_thon[b].append(rd.choice(to_thon[a]))
    for t in to_thon:
        if rd.random() < .45:
            thon_cu[t] = {rd.choice(TEN_CU): [str(x) for x in rd.sample(range(1, 48), rd.randint(0, 4))] + ([] if rd.random() < .8 else ['2a'])
                          for _ in range(rd.randint(1, 2))}
    if len(thon_cu) >= 2 and rd.random() < .5:                         # thôn cũ tách
        a, b = rd.sample(list(thon_cu), 2)
        c = rd.choice(list(thon_cu[a]))
        thon_cu[b][c] = list(thon_cu[a][c])
    x = rd.random()
    if x < .25:
        quy_doi = None
    elif x < .45:
        quy_doi = {'mac_dinh': [{'to_tu': 1, 'to_den': 9, 'cong': 20}, {'to_tu': 10, 'to_den': 9999, 'cong': 0}]}
    elif x < .55:
        quy_doi = {}
    else:
        quy_doi = {'xa_moi': 'Cẩm Lý', 'xa_cu': [
            {'ten': 'Cẩm Lý', 'to_tu': 1, 'to_den': 30, 'cong': 0},
            {'ten': 'Vũ Xá', 'to_tu': 1, 'to_den': 8, 'cong': rd.choice([10, 12, 22])},
            {'ten': 'Đan Hội', 'to_tu': 1, 'to_den': 12, 'cong': rd.choice([18, 15]), 'to_doi_thua': rd.sample(range(15, 31), 3)}]}
        if rd.random() < .6:
            quy_doi['thon_xa_cu'] = {rd.choice(thon): 'Đan Hội'} if thon else {}
    return to_thon, thon_cu, quy_doi


def ma_thua(rd, to_thon):
    tat_ca = [x for ds in to_thon.values() for x in ds] or ['1']
    x = rd.random()
    if x < .75:
        to = rd.choice(tat_ca)
    elif x < .9:
        to = str(rd.randint(31, 34))                                     # tờ chưa gán thôn
    elif x < .95:
        to = rd.choice(['0' + rd.choice(tat_ca), 'B', '²'][:2 if rd.random() < .9 else 3])
    else:
        return rd.choice(['', 'X12', '5'])
    return f'{to}_{rd.randint(1, 60)}'


def thua_buoc1(rd, thon, to_thon, thon_cu):
    to3 = [x for cu in thon_cu.values() for ds in cu.values() for x in ds] or ['1']
    out = []
    for _ in range(rd.randint(0, 3)):
        tdp = rd.choice([bien_the(rd, rd.choice(thon).strip() or 'An') if thon else '', 'Khác', '', rd.choice(TEN)])
        thua = {}
        for _ in range(rd.randint(0, 35)):
            thua.setdefault(ma_thua(rd, to_thon), {'can': rd.random() < .4, 'quy': rd.random() < .5, 'xa3': '',
                                                   'to3': rd.choice(to3) if rd.random() < .4 else '', 'nhom': rd.choice(NHOM)})
        out.append((tdp, thua))
    return out


def dong_ra_soat(rd, thon, to_thon, b1):
    """Dòng bảng rà soát của vài phiên OCR: (mã phiên, thôn của phiên, {cột: giá trị ô})."""
    ma_b1 = [m for _, thua in b1 for m in thua] or ['1_1']
    out = []
    for p in range(rd.randint(0, 3)):
        phien = f'phien_{p:02d}'
        thon_p = rd.choice([*(t for t in thon), 'Lạ', '', *(bien_the(rd, t.strip() or 'An') for t in thon[:1])]) if thon else ''
        for i in range(rd.randint(0, 25)):
            don = rd.random() < .4
            m = rd.choice(ma_b1) if rd.random() < .6 else ma_thua(rd, to_thon)
            to, _, thua = m.partition('_')
            if rd.random() < .1:                                         # đơn ghi số tờ xã cũ
                to = str(rd.randint(1, 12))
            o = {'ma': rd.choice([f'HS{rd.randint(1, 15):03d}', f'CHUACOGIAY_07519_{to}_{thua}', 'DDK_CHUA_RO_an', '', None])
                 if don else rd.choice([f'HS{rd.randint(1, 15):03d}', f'GCN {rd.randint(1, 9)}', '']),
                 'tt': rd.choice(TT), 'C': f'CHUACOGIAY_07519_{to}_{thua}' if don and rd.random() < .5 else rd.choice(['', 'X', None])}
            if don:
                o['T'], o['U'] = rd.choice([to, int(to) if to.isdecimal() else to, '', None]), rd.choice([thua, thua, ''])
                o['V'], o['W'] = rd.choice(['', None, to]), rd.choice(['', thua])
            else:
                o['V'], o['W'] = rd.choice([to, to, f'{to}.0', '', None]), rd.choice([thua, thua, '', None])
                o['T'], o['U'] = rd.choice(['', to, '9']), rd.choice(['', thua])
            o['Z'] = rd.choice(LOAI)
            if rd.random() < .05:
                o['V'] = 12.0
            out.append((phien, thon_p, {k: v for k, v in o.items() if rd.random() > .03}))
            if rd.random() < .15:                                       # cùng hồ sơ thêm dòng (GCN nhiều người)
                out.append((phien, thon_p, dict(o, tt=rd.choice(TT))))
    if out and rd.random() < .3:                                        # cùng hồ sơ ở hai phiên
        p, t, o = rd.choice(out)
        out.append(('phien_99', t, dict(o, tt='Đã kiểm')))
    return out


def nguon_gia(rd, thon=None):
    thon = thon if thon is not None else ds_thon(rd)
    to_thon, thon_cu, quy_doi = dia_ban(rd, thon)
    b1 = thua_buoc1(rd, thon, to_thon, thon_cu)
    ho_so = B.merge_dossiers(dong_ra_soat(rd, thon, to_thon, b1))
    d = {'to_thon': to_thon, 'thon_cu': thon_cu, 'thua_buoc1': b1, 'ho_so': ho_so, 'thon': list(thon),
         'nhat_ky_loi': 'nhật ký quy chủ hỏng (file giả)' if rd.random() < .03 else None}
    x = rd.random()
    if x < .35:
        d['so_ban_giao'] = {config.dossier_code_key(h['ho_so']) for h in ho_so if h['ho_so'] and rd.random() < .5}
    elif x < .45:
        d['so_ban_giao'] = None
    elif x < .5:
        d['so_ban_giao'] = {'$loi': 'không đọc được sổ bàn giao (file giả hỏng)'}
    if rd.random() < .85:
        d['quy_doi_to'] = quy_doi
    return d, quy_doi


def thong_ke_ngau_nhien(rd):
    tk = {'thua': rd.randint(0, 5000), 'tinh': rd.randint(0, 6000), 'chung': rd.choice([0, 0, rd.randint(1, 500)]),
          'chua_gan': rd.choice([0, rd.randint(1, 400)]), 'ngoai': rd.choice([0, rd.randint(1, 3000)]),
          'to_chua_gan': {str(t): rd.randint(1, 50) for t in rd.sample(range(1, 60), rd.randint(0, 3))},
          'khong_thon': rd.choice([0, rd.randint(1, 30)]),
          'ly_do_chua_khop': {k: rd.choice([0, rd.randint(1, 900)]) for k in B.MISMATCH_REASON},
          'don_quy_doi': rd.choice([0, rd.randint(1, 20)])}
    return tk


# ---------------------------------------------------------------- file báo cáo
def tao_file(rd, thon=None):
    """File báo cáo như lượt chạy đầu tạo ra (create_template + use_locality_sheet), đã ghi rồi mở lại. → (wb, thon, sheet_village, old_village, quy_doi)."""
    thon = thon if thon is not None else ds_thon(rd)
    to_thon, thon_cu, quy_doi = dia_ban(rd, thon)
    wb = B.create_template(rd.choice(['Cẩm Lý', 'Việt Yên', '', 'Hùng Lãm']), thon, rd.choice(['Xã', 'Phường', '', 'Đặc khu']),
                   rd.choice(['', '', 'đến 01/11/2026', 'Tháng 11/2026']))
    if rd.random() < .8:
        B.use_locality_sheet(wb, thon, to_thon, thon_cu, quy_doi)
    if rd.random() < .2:
        ve_khung_cu(rd, wb)
    return luu_mo(wb), thon, to_thon, thon_cu, quy_doi


def _xoa_o(ws, r, c):
    ws._cells.pop((r, c), None)


def ve_khung_cu(rd, wb):
    """File tạo theo khung trước 17/11/2026: TỔNG HỢP chưa có khối O–T, E = C + D, H / I không ẩn; dòng 13 của sheet thôn trống."""
    ws = wb[B.SHEET_TOTAL]
    for v in list(ws.merged_cells.ranges):
        if v.min_col >= 15:
            ws.unmerge_cells(v.coord)
    for (r, c) in list(ws._cells):
        if c >= 15:
            _xoa_o(ws, r, c)
    for c in 'HI':
        ws.column_dimensions[c].hidden = False
    for r in B.row_total_box(ws).values():
        ws.cell(r, 5).value = f'=C{r}+D{r}'
    if rd.random() < .5:
        ws['F3'].value = 'Triển khai thực hiện'
    for ws in wb.worksheets[1:]:
        if ws.title in B.SHEET_AUX:
            continue
        for c in range(1, 12):
            _xoa_o(ws, B.ROW_OUTSIDE, c)
        ws.cell(B.ROW_TOTAL, 3).value = '=IF(\'TỔNG HỢP\'!E6>0,1,0)'


def _go(ws, r, c, v):
    """Gõ vào ô như trong Excel (ô bị gộp thì không gõ được)."""
    if not isinstance(ws.cell(r, c), MergedCell):
        ws.cell(r, c).value = v


def sua_tay(rd, wb, ngay=None):
    """Người dùng mở file trong Excel và sửa: gõ số / chữ / ngày vào ô số, gõ đè ô tự đếm (nền xám), xóa ô, gõ kỳ theo dõi, ghi chú
    riêng, xóa chữ TỔNG CỘNG, đổi tên sheet, thêm / xóa sheet, gộp ô."""
    ws_tong = wb[B.SHEET_TOTAL] if B.SHEET_TOTAL in wb.sheetnames else wb.worksheets[0]
    thon = [ws for ws in wb.worksheets if ws.title not in (B.SHEET_TOTAL, *B.SHEET_AUX)]
    gia = [lambda: rd.randint(0, 40), lambda: float(rd.randint(0, 40)) + rd.choice([0, .5, .25]), lambda: str(rd.randint(0, 9)),
           lambda: 'abc', lambda: None, lambda: '=1+1', lambda: datetime(2026, 11, rd.randint(1, 20)), lambda: True, lambda: '',
           lambda: rd.choice([' 12 ', '1e3', 'nan', '1_000', '٣', '2.5', '-3.5']), lambda: time(8, 30), lambda: timedelta(0)]
    for ws in thon:
        for _ in range(rd.randint(0, 6)):
            r, c = rd.randint(B.ROW_KIND, B.ROW_TOTAL), rd.randint(3, 11)
            _go(ws, r, c, rd.choice(gia)())
        for _ in range(rd.randint(0, 3)):                              # ô H / I: số tay, hoặc gõ đè số tự đếm (nền xám giữ nguyên)
            r, c = rd.randint(B.ROW_KIND, B.ROW_OUTSIDE), rd.choice([8, 9])
            _go(ws, r, c, rd.choice([rd.randint(0, 9), None, 3]))
            if rd.random() < .5:
                ws.cell(r, c).fill = PatternFill('solid', fgColor=rd.choice([B.FROM_TEMPLATE, B.FROM_TEMPLATE.lower(), 'FFEDEDED', B.IMPORT_TEMPLATE]))
        if rd.random() < .2:
            r = rd.randint(B.ROW_KIND, B.ROW_OUTSIDE)
            _go(ws, r, 11, rd.choice(['20/11/2026', '2026-11-03', ' 3/1/2026 ', '31/02/2026', '١/٢/٢٠٢٦', 'hôm qua']))
        if rd.random() < .04:
            ws.merge_cells(start_row=B.ROW_KIND, start_column=8, end_row=B.ROW_KIND, end_column=9)
        if rd.random() < .05:
            _go(ws, B.ROW_OUTSIDE, 2, None)
        if rd.random() < .08:
            ws.title = rd.choice(['TDP ', 'Thôn ', '']) + ws.title.upper()[:20] + rd.choice(['', ' ', '_1'])
    if rd.random() < .3:
        ws_tong['A2'].value = rd.choice(['Kỳ theo dõi: Quý IV/2026', 'Kỳ theo dõi: đến 01/11/2026', '', None, 'Tháng 11',
                                         'Kỳ theo dõi:  đến 05/11/2026 ', 12])
    dong = B.row_total_box(ws_tong)
    for r in dong.values():
        for c in (3, 4):
            if rd.random() < .3:
                _go(ws_tong, r, c, rd.choice([rd.randint(0, 300), None, 'x', 2.0]))
    r_tong = B._grand_total_row(ws_tong)
    if r_tong and rd.random() < .12:
        _go(ws_tong, r_tong + 2, 1, rd.choice(['Người lập: Nguyễn Văn A', 'Ghi chú: cũ', 0, '', '  ']))
    if r_tong and rd.random() < .04:
        _go(ws_tong, r_tong, 2, 'Tổng')
    if r_tong and rd.random() < .04:
        ws_tong.merge_cells(start_row=r_tong + 2, start_column=1, end_row=r_tong + 2, end_column=20)
    if rd.random() < .06:
        x = wb.create_sheet('Ghi chép')
        x['A1'] = 'nháp'
    if thon and rd.random() < .05:
        del wb[rd.choice(thon).title]
    if rd.random() < .03 and B.NOTE_SHEET in wb.sheetnames:
        wb[B.NOTE_SHEET].title = 'lưu ý'
    if rd.random() < .03:
        ws_tong.title = 'Tổng Hợp'
    return luu_mo(wb)


def ngay_ngau_nhien(rd):
    return date(2026, rd.randint(10, 12), rd.randint(1, 28))


def ghi_cot(wb, rd):
    """Bản "tính lại" giả của LibreOffice: ô công thức thành số / mã lỗi (đọc bằng data_only như check_recalculation)."""
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for c in row:
                if isinstance(c.value, str) and c.value.startswith('='):
                    c.value = rd.choice([rd.randint(0, 99), float(rd.randint(0, 99)), '#REF!', '#DIV/0!', None, 'x'])
    return wb


__all__ = ['B', 'config', 'get_column_letter']
